"""Turn an OpenAPI 3, Swagger 2 or Postman 2.x document into a list of operations."""
import json
import re
from collections import deque
from itertools import islice
from urllib.parse import unquote

from .store import MAX_FILE_BYTES, MAX_OPS, encode
from .text import Cutter, as_dict, as_list, clip, first_line, line, plain, text_of

TEXT_MAX = 300       # imposed (L2-20): summary and each description
BODY_TIERS = 3       # imposed (L2-20): body tiers kept below the root
PARAMS_MAX = 100     # imposed (L2-20)
ENUM_MAX = 20        # imposed (L2-20)
TAGS_MAX = 5         # imposed (L2-20)
NAME_MAX = 300       # imposed (L2-44): characters of a parameter or field name
ADDRESS_MAX = 8000   # imposed (L2-44, RFC 9110 section 4.1): bytes of the full address of an operation
BODY_NODES = 1111    # fields, items and options kept of one body, root included; see quyet-dinh.md
# What one field, operation and parameter cost in the map file at the very least, their names aside.
NODE_BYTES = len('"":{"type":"string"},')
OP_BYTES = len('{"method":"GET","path":,"operation_id":"","summary":"","tags":[],"params":[],"body":null,'
               '"source":"openapi","verified":true},')
PARAM_BYTES = len('{"name":"","in":"query","required":false,"type":"string","description":""},')
METHODS = ("get", "put", "post", "delete", "patch", "head", "options")     # what the API tool can send
NOTE_SEVERAL = "several auth schemes declared"
NOTE_PACK = "needs a ready-made pack (token exchange)"
NOTE_UNSUPPORTED = "unsupported auth scheme"
NOTE_REASON = {NOTE_SEVERAL: "several", NOTE_PACK: "pack", NOTE_UNSUPPORTED: "unsupported"}
_SERVER = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*:)?//([^/?#]*)")
_VARIABLE = re.compile(r"\{([^{}/]+)\}")
_POSTMAN_VAR = re.compile(r"\{\{([^{}]*)\}\}")
# The server part of a Postman address: after a scheme (or a variable for it), or a leading variable, or a host name.
# (?=(x+))\3 takes a run of characters once and for all: no trying again with less of it.
_POSTMAN_SERVER = re.compile(
    r"(?:(?:\{\{[^{}]*\}\}|[A-Za-z][A-Za-z0-9+.-]*):)?//((?:\{\{[^{}]*\}\}|[^/?#])*)"
    r"|(\{\{[^{}]*\}\}(?:[.:-](?:\{\{[^{}]*\}\}|[^/?#{}])*)?)"
    r"|(?=([^/?#:{}]+))\3(:\d+)?(?=[/?#]|$)")
_SLASHES = re.compile("//+")
_CUT_SEGMENT = re.compile("[?#][^/]*")
_COLON_VAR = re.compile("(?<![^/]):([^/]+)")
_QUERY_KEY = re.compile("(?<![^?&])[^&=]+")
_BLANKS = re.compile(r"\s*")
_LOOSE_VAR = re.compile(r'"(?:[^"\\]|\\.)*"|\{\{[^{}]*\}\}')
_QUERY_NAME = re.compile(r"[A-Za-z0-9_.\-\[\]]+")
_TOKEN_EXCHANGE = ("oauth2", "oauth", "oauth1", "openidconnect")
_FORM = "application/x-www-form-urlencoded"
_SAMPLES = {name: {"type": name} for name in ("object", "boolean", "integer", "number", "string", "null")}


class NotASpec(Exception):
    """The document parsed but is none of the three supported kinds."""


class TooLong(Exception):
    """An operation cannot be called without something too long to keep, or no operation is left."""


def detect_kind(doc) -> str:
    if not isinstance(doc, dict):
        return ""
    if isinstance(as_dict(doc.get("collection")).get("item"), list):
        doc = doc["collection"]
    if str(doc.get("openapi", "")).startswith("3"):
        return "openapi3"
    if str(doc.get("swagger", "")).startswith("2"):
        return "swagger2"
    info = as_dict(doc.get("info"))
    if isinstance(doc.get("item"), list) and ("postman" in str(info.get("schema", "")).lower()
                                              or "_postman_id" in info):
        return "postman"
    return ""


def _enabled(rows) -> list:
    """Rows of a Postman table that are not switched off."""
    return [row for row in map(as_dict, as_list(rows)) if row.get("disabled") is not True]


def _squeeze(part: str, start: int = 0):
    """An address from `start` on, without its query, fragment and spare slashes. False when it is too long:
    megabytes are counted where they are, and only what may be kept is ever copied."""
    end = min((at for at in (part.find("?", start), part.find("#", start)) if at >= 0), default=len(part))
    if end - start - part.count("/", start, end) > ADDRESS_MAX:
        return False
    return _SLASHES.sub("/", part[start:end])


def _clean(part: str, start: int = 0):
    part = _squeeze(part, start)
    return part and part.strip("/")


class SpecReader:
    """base_path: path of the owner's base URL; origin_text: 'https://host[:port]';
    host: its lower-case host name; skip: {(place, lower name)} Naota attaches itself;
    hide: masks the keys of the connection, the longest of which has longest_key characters;
    expired: tells that nobody waits for the result any more."""

    def __init__(self, doc, base_path: str, origin_text: str, host: str, skip=(), valid_header=None,
                 hide=None, longest_key: int = 0, expired=None):
        self.doc = doc["collection"] if detect_kind(doc) == "postman" and "collection" in doc else doc
        self.kind = detect_kind(doc)
        self.base = "/" + "/".join(seg for seg in base_path.split("/") if seg)
        self.base = "" if self.base == "/" else self.base
        self.origin_text = origin_text
        self.host = host
        self.skip = {(place, name.lower()) for place, name in skip}
        self.valid_header = valid_header or (lambda name: True)
        self.expired = expired or (lambda: False)
        self._cut = Cutter(TEXT_MAX, hide, longest_key)
        self.ops = []
        self.seen = set()
        self.truncated = False
        self._targets, self._refs = {}, {}   # reference -> where it leads, and what stays of it when it is not followed
        self._names, self._servers = {}, {}  # long names already judged; id of a list of servers -> the list, its path
        self._listed = 0         # least bytes the operations listed so far take in the map file
        self._shared = {}        # source node -> its compact copy, one object however often it is used
        self._params, self._media = {}, {}
        self._pool = MAX_FILE_BYTES          # what is read beyond the file ceiling could never be saved
        self._jobs_left = 1

    def read(self) -> dict:
        if not self.kind:
            raise NotASpec()
        info = as_dict(self.doc.get("info"))
        if self.kind == "postman":
            auth = self._postman_auth(self.doc.get("auth"))
            self._postman()
        else:
            schemes = (as_dict(self.doc.get("components")).get("securitySchemes")
                       if self.kind == "openapi3" else self.doc.get("securityDefinitions"))
            auth = self._declared_auth(as_dict(schemes))
            self._paths()
        if self.truncated and not self.ops:
            raise TooLong()                      # nothing left that is worth a map
        return {"kind": self.kind, "title": self._cut(line, info.get("title") or info.get("name")),
                "operations": self.ops, "spec_truncated": self.truncated,
                "auth_style": auth[0], "auth_note": auth[1]}

    # ---- shared pieces -------------------------------------------------

    def _fits(self, path) -> bool:
        """Count one more operation, False when its address is too long (None). More than a map file holds is not listed."""
        self._listed += OP_BYTES + len(encode(path)) if path is not None else 0
        self.truncated = self.truncated or path is None or self._listed > MAX_FILE_BYTES
        return path is not None

    def _build(self, jobs: list, make) -> None:
        """Jobs are listed first so every body gets a fair share of the pool."""
        for done, job in enumerate(jobs):
            if len(self.ops) == MAX_OPS:
                self.truncated = True
                break
            if self.expired():
                raise TimeoutError()
            self._jobs_left = min(len(jobs) - done, MAX_OPS - len(self.ops))
            try:
                op = make(*job)
            except TooLong:                      # this one goes alone
                self.truncated = True
                continue
            key = (op["method"], op["path"])
            if key not in self.seen:             # duplicates inside one file keep the first
                self.seen.add(key)
                self.ops.append(op)

    def _address(self, server, path: str):
        """The path to store, None when its full address is too long: relative to the owner's base URL, or a full
        address when the file puts it outside. Without a server (None) it lies under the base URL in any case."""
        path = (f"/{server}{path}" if server else path) or "/"
        below = path == self.base or path.startswith(self.base + "/")
        stored = path[len(self.base):] or "/" if below else path if server is None else self.origin_text + path
        full = stored if server is not None and not below else self.origin_text + self.base + stored
        return stored if len(full.encode("utf-8", "replace")) <= ADDRESS_MAX else None

    def _share(self) -> int:
        """Bytes this operation may still use, so a file that repeats itself cannot fill memory."""
        return max(self._pool // self._jobs_left, 1)

    def _op(self, method, path, op_id, summary, tags, params, body) -> dict:
        room, kept = self._share(), []
        for param in params[:PARAMS_MAX]:
            room -= PARAM_BYTES + len(param["name"])
            if room < 0:
                self.truncated = True
                break
            self._pool -= PARAM_BYTES + len(param["name"])
            kept.append(param)
        return {"method": method, "path": path, "operation_id": self._cut(clip, op_id),
                "summary": summary,
                "tags": [t for t in (self._cut(clip, t) for t in as_list(tags)) if t][:TAGS_MAX],
                "params": kept, "body": body, "source": "openapi", "verified": False}

    def _param(self, name, place, required, kind, description, allowed=""):
        name = self._name(name, place == "path" or required is True)
        if not name or (place, name.lower()) in self.skip:
            return None
        if place == "header" and name.lower() in ("authorization", "content-type"):
            return None
        return {"name": name, "in": place, "required": place == "path" or required is True,
                "type": self._type(kind) or "string", "description": (allowed + self._cut(line, description)).strip()}

    def _name(self, value, needed: bool = False):
        """A name whole, or None and a cut mark when it is too long: a shortened name calls something else."""
        name = text_of(value)
        if len(name) > NAME_MAX and name not in self._names:         # one long name may serve thousands of operations
            end = _BLANKS.match(name).end() + NAME_MAX   # judged where it is: megabytes are not copied
            self._names[name] = name[end - NAME_MAX:end].strip() if _BLANKS.fullmatch(name, end) else None
        name = self._names[name] if len(name) > NAME_MAX else name.strip()
        self.truncated = self.truncated or name is None
        if needed and name is None:
            raise TooLong()
        return name

    def _left_ref(self, ref: str) -> dict:
        """What stays of a reference that is not followed: its name."""
        if ref not in self._refs:
            tail = ref[ref.rfind("/") + 1:]
            name = self._name(unquote(tail) if len(tail) <= ADDRESS_MAX else tail)
            self._refs[ref] = {"$ref": name} if name else {}
        return self._refs[ref]

    def _type(self, kind) -> str:
        if isinstance(kind, list):
            kind = next((k for k in kind if isinstance(k, str) and k != "null"), "")
        return self._cut(clip, kind) if isinstance(kind, str) else ""

    def _allowed(self, *holders) -> str:
        """The values a parameter accepts, as words in front of its description (L2-34)."""
        places = []
        for holder in holders:
            node = self._flatten(self._deref(holder), ())
            for place in (node, self._flatten(self._deref(node.get("items")), ())):
                places += [place] + [self._deref(o) for key in ("oneOf", "anyOf") for o in as_list(place.get(key))]
        values = []
        for place in places:
            for value in as_list(place.get("enum")):
                value = json.dumps(value) if isinstance(value, bool) else self._cut(line, value)
                if value and value not in values:
                    values.append(value)
                if len(values) > ENUM_MAX:
                    return f"Allowed values (first {ENUM_MAX}): {' | '.join(values[:ENUM_MAX])}. "
        return f"Allowed values: {' | '.join(values)}. " if values else ""

    def _target(self, ref: str):
        """Resolve a pointer inside this file only."""
        if ref not in self._targets:
            node, more, rest = self.doc, True, ref.removeprefix("#/")
            while more:                                  # part by part: a stranger may write millions of them
                raw, more, rest = rest.partition("/")
                part = unquote(raw).replace("~1", "/").replace("~0", "~")
                if isinstance(node, dict):
                    node = node.get(part, node.get(raw))
                elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
                    node = node[int(part)]
                else:
                    node = None
                    break
            self._targets[ref] = node
        return self._targets[ref]

    def _follow(self, node, trail=()):
        """(node, trail, cut): cut is what stays of a reference that cannot be followed."""
        while isinstance(node, dict) and isinstance(node.get("$ref"), str):
            ref = node["$ref"]
            if ref in trail or not ref.startswith("#/"):
                return None, trail, self._left_ref(ref)
            trail = trail + (ref,)
            node = self._target(ref)
            if not isinstance(node, dict):
                return None, trail, self._left_ref(ref)
        return (node if isinstance(node, dict) else None), trail, {}

    def _deref(self, node) -> dict:
        return self._follow(node)[0] or {}

    def _flatten(self, node: dict, trail, level: int = 0) -> dict:
        """Merge allOf parts so inherited fields show as plain fields."""
        parts = node.get("allOf")
        if not isinstance(parts, list) or level > BODY_TIERS:
            return node
        merged = {k: v for k, v in node.items() if k != "allOf"}
        props, required = dict(as_dict(merged.get("properties"))), list(as_list(merged.get("required")))
        for part in parts:
            part, part_trail, _cut = self._follow(part, trail)
            if part is None:
                continue
            part = self._flatten(part, part_trail, level + 1)
            props.update(as_dict(part.get("properties")))
            required += as_list(part.get("required"))
            for key in ("type", "format", "description", "enum", "items"):
                if key in part:
                    merged.setdefault(key, part[key])
        if props:
            merged["properties"], merged["required"] = props, required
        return merged

    def compact(self, schema) -> dict:
        """Breadth-first copy of a schema: top fields first, bounded tiers, fields and bytes."""
        share = self._share()
        self._room, self._nodes = share, BODY_NODES - 1
        root, queue = {}, deque()
        queue.append((schema, root, 0, ()))
        while queue:
            self._fill(*queue.popleft(), queue)
        self._pool -= share - self._room
        return root

    def _take(self, name: str = "") -> bool:
        """Pay for one more field; False (and a cut mark) when the body has had its share."""
        cost = NODE_BYTES + len(name)
        if self._nodes < 1 or cost > self._room:
            self.truncated = True
            return False
        self._nodes -= 1
        self._room -= cost
        return True

    def _facts(self, src: dict) -> dict:
        """What a node says about itself, without its children."""
        out, props = {}, as_dict(src.get("properties"))
        kind = self._type(src.get("type")) or ("object" if props else "array" if isinstance(src.get("items"), dict) else "")
        for key, text in (("type", kind), ("format", self._cut(clip, src.get("format"))),
                          ("description", self._cut(line, src.get("description")))):
            if text:
                out[key] = text
        if isinstance(src.get("enum"), list):
            out["enum"] = [v if isinstance(v, (int, float, bool)) or v is None else self._cut(clip, v)
                           for v in src["enum"][:ENUM_MAX] if not isinstance(v, (dict, list))]
        return out

    @staticmethod
    def _options(src: dict) -> list:
        return [o for key in ("oneOf", "anyOf") for o in as_list(src.get(key)) if isinstance(o, dict)]

    def _child(self, sub, depth: int, trail, queue) -> dict:
        """The copy of a child node: shared when nothing below it is kept, else filled later from the queue."""
        ref = as_dict(sub).get("$ref")
        if isinstance(ref, str) and ref in trail:
            sub, last = {"$ref": ref}, None                  # a circle: only the name stays
        else:
            last = depth >= BODY_TIERS
        key = (ref if last is None else id(sub), last)
        if key not in self._shared:                          # the source is stored too, so its id stays its own
            self._shared[key] = sub, self._end(sub, last)
        end = self._shared[key][1]
        if end is None:
            end = {}
            queue.append((sub, end, depth, trail))
        return end

    def _end(self, sub, last):
        """The compact copy of a node without kept children, or None when it has some."""
        ref = as_dict(sub).get("$ref")
        if last is None:
            return self._left_ref(ref)
        src, trail, cut = self._follow(sub)
        if src is None:
            return cut
        src = self._flatten(src, trail)
        if as_dict(src.get("properties")) or isinstance(src.get("items"), dict) or self._options(src):
            if not last:
                return None
            if isinstance(ref, str):
                return self._left_ref(ref)
        return self._facts(src)

    def _fill(self, src, dst: dict, depth: int, trail, queue) -> None:
        src, trail, cut = self._follow(src, trail)
        if src is None:
            dst.update(cut)
            return
        src = self._flatten(src, trail)
        dst.update(self._facts(src))
        kept = {}
        for name, sub in as_dict(src.get("properties")).items():
            name = str(name)
            if len(name) > NAME_MAX:
                self.truncated = True
                continue
            if not self._take(name):
                break
            kept[name] = self._child(sub, depth + 1, trail, queue)
        if kept:
            dst["properties"] = kept
            required = [str(n) for n in as_list(src.get("required")) if str(n) in kept]
            if required:
                dst["required"] = required
        if isinstance(src.get("items"), dict) and self._take():
            dst["items"] = self._child(src["items"], depth + 1, trail, queue)
        for option in self._options(src):
            if not self._take():
                break
            dst.setdefault("anyOf", []).append(self._child(option, depth + 1, trail, queue))

    def _sample_schema(self, value, depth: int = 0) -> dict:
        """Describe an example value without keeping the value itself."""
        if isinstance(value, dict):
            if depth > BODY_TIERS:
                return _SAMPLES["object"]
            return {"type": "object", "properties": {str(k): self._sample_schema(v, depth + 1) for k, v in value.items()}}
        if isinstance(value, list):
            first = self._sample_schema(value[0], depth + 1) if value and depth < BODY_TIERS else {}
            return {"type": "array", "items": first}
        names = ((bool, "boolean"), (int, "integer"), (float, "number"), (str, "string"))
        return _SAMPLES[next((name for kind, name in names if isinstance(value, kind)), "null")]

    # ---- authentication ------------------------------------------------

    def _key_style(self, place, name):
        """(style, note) for an API key carried in a header or a query parameter."""
        name = self._name(name) or ""
        if place == "header" and name and self.valid_header(name):
            self.skip.add(("header", name.lower()))
            return f"{name}: {{key}}", ""
        if place == "query" and _QUERY_NAME.fullmatch(name):
            self.skip.add(("query", name.lower()))
            return f"?{name}={{key}}", ""
        return "", NOTE_UNSUPPORTED

    def _declared_auth(self, schemes: dict) -> tuple:
        for scheme in schemes.values():      # every declared key name is one Naota may attach
            scheme = self._deref(scheme)
            if str(scheme.get("type", "")).lower() == "apikey":
                self._key_style(scheme.get("in"), scheme.get("name"))
        if not schemes:
            return "", ""
        if len(schemes) > 1:
            return "", NOTE_SEVERAL
        scheme = self._deref(next(iter(schemes.values())))
        kind = str(scheme.get("type", "")).lower()
        if kind == "apikey":
            return self._key_style(scheme.get("in"), scheme.get("name"))
        how = str(scheme.get("scheme", "")).lower() if kind == "http" else kind
        if kind in ("http", "basic") and how in ("bearer", "basic"):
            return f"Authorization: {how.capitalize()} {{key}}", ""
        if kind in _TOKEN_EXCHANGE:
            return "", NOTE_PACK
        return "", NOTE_UNSUPPORTED

    def _postman_auth(self, auth) -> tuple:
        auth = as_dict(auth)
        kind = str(auth.get("type", "")).lower()
        if kind in ("", "noauth"):
            return "", ""
        if kind in ("bearer", "basic"):
            return f"Authorization: {kind.capitalize()} {{key}}", ""
        if kind == "apikey":
            pairs = {str(as_dict(p).get("key")): as_dict(p).get("value") for p in as_list(auth.get("apikey"))}
            return self._key_style(pairs.get("in") or "header", pairs.get("key"))
        if kind in _TOKEN_EXCHANGE:
            return "", NOTE_PACK
        return "", NOTE_UNSUPPORTED

    # ---- OpenAPI 3 and Swagger 2 ---------------------------------------

    def _server_path(self, servers):
        """Path of the server the file declares, None when it declares none, False when it is too long."""
        if id(servers) not in self._servers:             # the list is kept too, so its id stays its own
            self._servers[id(servers)] = servers, self._choose_server(servers)
        return self._servers[id(servers)][1]

    def _choose_server(self, servers):
        first = None
        for server in as_list(servers):
            server = as_dict(server)
            url = server.get("url")
            if not isinstance(url, str) or not url.strip():
                continue
            found = _SERVER.match(url)
            known = found and found.end() <= ADDRESS_MAX        # a host longer than that is not the owner's
            host = found.group(1).rpartition("@")[2].partition(":")[0].lower() if known else ""
            path = self._filled(url, found.end() if found else 0, as_dict(server.get("variables")))
            if not found or "{" in host or host == self.host:
                return path                  # the owner's host wins over other entries
            first = path if first is None else first
        return first

    @staticmethod
    def _filled(url: str, last: int, variables: dict):
        """The clean path that begins at `last`, with the defaults of its variables; False when it is too long."""
        out, size = [], 0
        for hole in _VARIABLE.finditer(url, last):
            value = _squeeze(text_of(as_dict(variables.get(hole.group(1))).get("default")).strip())
            size += len(value or "/")
            if value is False or size > ADDRESS_MAX:     # a few variables could repeat megabytes
                return False
            out += [url[last:hole.start()], value]
            last = hole.end()
        return _clean("".join(out) + url[last:]) if out else _clean(url, last)

    def _paths(self) -> None:
        if self.kind == "swagger2":
            host, common = (text_of(self.doc.get(k)).strip() for k in ("host", "basePath"))
            common = _clean(common) if host or common else None
        else:
            common = self._server_path(self.doc.get("servers"))
        jobs = []
        for raw_path, item in as_dict(self.doc.get("paths")).items():
            item, raw_path = self._deref(item), str(raw_path)
            server = self._server_path(item.get("servers")) if self.kind == "openapi3" else None
            server = common if server is None else server        # servers of the path itself win
            path = False if server is False else _clean(raw_path)
            if path is not False:
                path = (path and "/" + path) + ("/" if raw_path.partition("?")[0].rstrip().endswith("/") else "")
            path = None if path is False else self._address(server, path)
            jobs += [(method, path, item[method], as_list(item.get("parameters")))
                     for method in METHODS if isinstance(item.get(method), dict) and self._fits(path)]
            if self._listed > MAX_FILE_BYTES:
                break
        self._build(jobs, self._openapi_op)

    def _title(self, summary, description) -> str:
        return self._cut(line, summary).rstrip() or self._cut(first_line, description)

    def _openapi_op(self, method: str, path: str, op: dict, shared: list) -> dict:
        params, body = self._inputs(shared + as_list(op.get("parameters")), op)
        return self._op(method.upper(), path, op.get("operationId"), self._title(op.get("summary"), op.get("description")),
                        op.get("tags"), params, body)

    def _inputs(self, declared: list, op: dict) -> tuple:
        merged, form, body = {}, {}, None
        consumes = as_list(op.get("consumes")) or as_list(self.doc.get("consumes"))
        ctype = self._cut(clip, consumes[0]) if consumes else ""
        for raw in declared:
            p = self._deref(raw)
            place = p.get("in")
            place = place if isinstance(place, str) else ""
            if place == "body":
                body = {"content_type": ctype or "application/json", "schema": self.compact(p.get("schema"))}
                if p.get("required") is True:
                    body["required"] = True
            elif place == "formData":
                name = self._name(p.get("name"), p.get("required") is True)
                if name is not None:
                    form[name] = p
            elif place in ("query", "path", "header"):
                if id(p) not in self._params:                    # p is kept too, so its id stays its own
                    kind = p.get("type") or self._deref(p.get("schema")).get("type")
                    self._params[id(p)] = p, self._param(p.get("name"), place, p.get("required"), kind,
                                                         p.get("description"), self._allowed(p, p.get("schema")))
                built = self._params[id(p)][1]
                if built:
                    merged[(built["name"], place)] = built     # the operation overrides the path level
        if form:
            schema = {"type": "object", "properties": {
                name: {k: p[k] for k in ("type", "format", "description", "enum", "items") if k in p}
                for name, p in form.items()},
                "required": [name for name, p in form.items() if p.get("required") is True]}
            body = {"content_type": ctype if "form" in ctype else _FORM, "schema": self.compact(schema)}
            if schema["required"]:
                body["required"] = True
        if self.kind == "openapi3" and "requestBody" in op:
            body = self._request_body(self._deref(op.get("requestBody")))
        return list(merged.values()), body

    def _request_body(self, request: dict):
        content = as_dict(request.get("content"))
        if not content:
            return None
        if id(content) not in self._media:                   # a part of the file, so its id stays its own
            names = [str(n) for n in content]
            self._media[id(content)] = next(
                (n for want in ("application/json", "json", "form") for n in names if want in n), names[0])
        ctype = self._media[id(content)]
        media = as_dict(content.get(ctype))
        if ctype.startswith("text/"):
            samples = [as_dict(e).get("value") for e in as_dict(media.get("examples")).values()]
            sample = media.get("example") or next((s for s in samples if s), "")
            return {"content_type": self._cut(clip, ctype), "example": self._cut(clip, sample)}
        body = {"content_type": self._cut(clip, ctype), "schema": self.compact(media.get("schema"))}
        if request.get("required") is True:
            body["required"] = True
        return body

    # ---- Postman 2.x ---------------------------------------------------

    def _postman(self) -> None:
        stack, jobs = [(iter(as_list(self.doc.get("item"))), [])], []   # no recursion: folders nest deeply
        while stack and self._listed <= MAX_FILE_BYTES:
            entries, tags = stack[-1]
            entry = next(entries, stack)
            if entry is stack:                           # this folder is done
                stack.pop()
                continue
            entry = as_dict(entry)
            name = self._cut(clip, entry.get("name"))
            if isinstance(entry.get("item"), list):
                stack.append((iter(entry["item"]), tags + [name] if name else tags))
            elif "request" in entry:
                request = entry["request"]
                request = {"url": request} if isinstance(request, str) else as_dict(request)
                method = request.get("method")
                method = method.strip().lower() if isinstance(method, str) and method.strip() else "get"
                if method in METHODS:
                    path, query = self._postman_place(request.get("url"))
                    if self._fits(path):
                        jobs.append((request, path, query, method.upper(), name, tags))
        self._build(jobs, self._postman_op)

    def _postman_place(self, url) -> tuple:
        """(path to store or None when the address is too long, where in the address its query lies)."""
        raw = plain(url if isinstance(url, str) else as_dict(url).get("raw"))
        url, server, end = as_dict(url), "", 0
        found = _POSTMAN_SERVER.match(raw[:ADDRESS_MAX + 1])     # a server that goes on after that is too long
        if found:
            name, port = found.group(3, 4)
            if name is None or port or "." in name[1:-1] or name == "localhost":
                server, end = next(part for part in found.groups() if part is not None), found.end()
        if end > ADDRESS_MAX:
            return None, ()
        if not raw:                                          # only the parts: host, path
            server = ".".join(map(text_of, as_list(url.get("host")))) or text_of(url.get("host"))
        stop = raw.find("#", end)
        stop = len(raw) if stop < 0 else stop
        mark = raw.find("?", end, stop)
        mark = stop if mark < 0 else mark
        path = url.get("path") or _squeeze(raw, end)
        path = path and self._postman_path(path if isinstance(path, list) else [path])
        if path is False:
            return None, ()
        return self._address("" if server and "{{" not in server else None, path or "/"), (raw, mark + 1, stop)

    @staticmethod
    def _postman_path(parts: list):
        """One clean path with its variables written {name}, False when it is too long."""
        segs, size = [], 0
        for part in map(text_of, parts):
            part = _clean(_CUT_SEGMENT.sub("", part))
            size += len(part or "")
            if part is False or size > ADDRESS_MAX:
                return False
            segs += [seg for seg in map(str.strip, part.split("/")) if seg]
        segs += [""] if len(parts) > 1 and segs and text_of(parts[-1]).endswith("/") else []
        return "/" + _POSTMAN_VAR.sub(r"{\1}", _COLON_VAR.sub(r"{\1}", "/".join(segs)))

    @staticmethod
    def _query_rows(where: tuple) -> list:
        """The names in 'a=1&b=2', no more than can be kept however long the text; of a name too long only that it is."""
        names = {}
        for found in _QUERY_KEY.finditer(*where):
            names[found.string[found.start():min(found.end(), found.start() + ADDRESS_MAX)]] = True
            if len(names) > PARAMS_MAX:
                break
        return [{"key": name} for name in names]

    def _postman_op(self, request: dict, path: str, query: tuple, method: str, name: str, tags: list) -> dict:
        url = as_dict(request.get("url"))
        names = dict.fromkeys(_VARIABLE.findall(path))
        params = [self._param(n, "path", True, "string", "") for n in islice(names, PARAMS_MAX)]
        notes = {self._name(as_dict(v).get("key")): as_dict(v).get("description")
                 for v in as_list(url.get("variable"))}
        for p in params:
            if p:
                p["description"] = self._note(notes.get(p["name"]))
        query = url.get("query") if isinstance(url.get("query"), list) else self._query_rows(query)
        for place, rows in (("query", query), ("header", request.get("header"))):
            for row in _enabled(rows):
                params.append(self._param(row.get("key"), place, False, "string", self._note(row.get("description"))))
        unique = list({(p["name"], p["in"]): p for p in params if p}.values())
        return self._op(method, path, "", self._title(name, self._text(request.get("description"))),
                        tags, unique, self._postman_body(as_dict(request.get("body"))))

    @staticmethod
    def _text(value):
        return value.get("content") if isinstance(value, dict) else value

    def _note(self, value) -> str:
        return self._cut(line, self._text(value))

    def _postman_body(self, body: dict):
        mode = body.get("mode")
        if mode in ("urlencoded", "formdata"):
            fields = {self._name(f.get("key")): {"type": "file" if f.get("type") == "file" else "string",
                                                     "description": self._note(f.get("description"))}
                      for f in _enabled(body.get(mode)) if self._name(f.get("key"))}
            ctype = _FORM if mode == "urlencoded" else "multipart/form-data"
            return {"content_type": ctype, "schema": self.compact({"type": "object", "properties": fields})}
        if mode == "graphql":
            fields = {"query": {"type": "string"}, "variables": {"type": "object"}}
            return {"content_type": "application/json", "schema": {"type": "object", "properties": fields}}
        if mode != "raw" or not isinstance(body.get("raw"), str) or not body["raw"].strip():
            return None
        sample = self._sample(body["raw"])
        if sample is None:
            return {"content_type": "text/plain", "example": self._cut(clip, body["raw"])}
        return {"content_type": "application/json", "schema": self.compact(self._sample_schema(sample[0]))}

    @staticmethod
    def _sample(raw: str):
        """[the example body] or None. A variable outside quotes is legal in Postman but not in JSON."""
        try:
            return [json.loads(raw)]
        except (ValueError, RecursionError):
            pass
        try:
            filled = json.loads(_LOOSE_VAR.sub(lambda m: m.group() if m.group()[0] == '"' else '""', raw))
        except (ValueError, RecursionError):
            return None
        return [filled] if isinstance(filled, (dict, list)) else None
