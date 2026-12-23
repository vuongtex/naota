"""On-disk API maps: one JSON file per connection, cached, searchable."""
import json
import math
import os
import re
import threading
import time
from collections import OrderedDict, deque
from functools import lru_cache
from itertools import chain
from pathlib import Path

from .text import ACTIONS, WHOLE, action_free, as_dict, as_list, asked_words, meaning, name_places, nouns_of, root, stem, words

ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")       # imposed: file names on customer disks
MAX_OPS = 5000                                    # imposed (10.7)
MAX_FILE_BYTES = 8 * 1024 * 1024                  # imposed (10.7)
READ_MAX = 1_900_000                              # characters search reads of one map; see quyet-dinh.md
ASKED_MAX = 410                                   # characters of a question that put in order; see quyet-dinh.md
SHOWN = 10                                        # imposed (loi-noi 28): a named kind is whole in the first ten
CACHE_MAPS = 2                                    # see quyet-dinh.md
BUSY_TOTAL_S = 3.0                                # imposed (L2-42): waiting longer would break it all alone
DETAIL_SHARES = 2                                 # body and parameters; see quyet-dinh.md
PRIORITY = {"preset": 0, "openapi": 1, "learned": 2}
_HOLE = re.compile(r"\{[^{}/]*\}")
_ORIGIN = re.compile(r"(?i)https?://[^/]*")
_HINTS = {"POST": root("create"), "PUT": root("update"), "PATCH": root("update"), "GET": root("list")}


def valid_id(conn_id) -> bool:
    return isinstance(conn_id, str) and bool(ID_RE.fullmatch(conn_id))


def op_key(op: dict) -> tuple:
    return str(op.get("method", "")).upper(), str(op.get("path", ""))


def split_path(path, origin_of=None) -> tuple:
    """(origin, path): query, fragment and spare slashes ignored; origin_of (S-2) makes
    'https://API.vn:443' and 'https://api.vn' one place."""
    text = str(path).partition("?")[0].partition("#")[0].strip()
    origin = ""
    found = _ORIGIN.match(text)
    if found:
        prefix, text = found.group(0).lower(), text[found.end():]
        origin = (origin_of(prefix) if origin_of else None) or prefix
    return origin, re.sub("//+", "/", text.strip("/"))       # one string: thousands of pieces cost ten times more


def same_op(op: dict, origin_of) -> tuple:
    """Equal for two records of one operation, however the address of its server is written."""
    method, path = op_key(op)
    return (method, *split_path(path, origin_of), path.endswith("/")) if _ORIGIN.match(path) else (method, path)


def _fits(pattern: str, said: str) -> bool:
    """Whether a segment fits a pattern whose holes stand for one character or more. No regular expression:
    a segment of a thousand holes would keep it busy for ever."""
    first, *parts = _HOLE.split(pattern)
    if not parts:
        return pattern == said
    at = len(first)
    for part in parts[:-1]:                              # the first place that will do leaves most for the others
        found = said.find(part, at + 1)
        if found < 0:
            return False
        at = found + len(part)
    return at < len(said) - len(parts[-1]) and said.startswith(first) and said.endswith(parts[-1])


def _end(path: str, most: float) -> str:
    """The last segments of a path of unusual length: they say what it is about."""
    return path if len(path) <= most else path[-most:][path[-most:].find("/") + 1:]


_ENCODER = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"))


def encode(data) -> bytes:
    return _ENCODER.encode(data).encode("utf-8", "replace")


def pieces(data: dict):
    """The bytes of encode(data), one operation at a time: a map is never in memory twice."""
    yield b"{"
    for place, (key, value) in enumerate(data.items()):
        yield (b"," if place else b"") + encode(key) + b":"
        if key == "operations":
            yield b"["
            for pos, op in enumerate(value):
                yield (b"," if pos else b"") + encode(op)
            yield b"]"
        else:
            yield encode(value)
    yield b"}"


class Index:
    """Lookup and search tables for one map, built on first use. No step may cost the square of a path's length."""

    def __init__(self, ops: list, origin_of=None):
        self.origin_of = origin_of
        self.exact, self.shapes = {}, {}     # shapes: paths with holes, by method, server, number of segments and first segment
        self.methods = {op_key(op)[0] for op in ops}
        self.size, self.everyone = len(ops), set(range(len(ops)))
        self.named = {}          # word -> positions of operations with it in path, id or summary
        self.other = {}          # word -> positions with it in method, tags or parameter names
        self.path_words, self.paths = [], set()
        self.texts = []          # all words of an operation, to find a piece of one
        self.lists = set()       # words the map puts before 'list': its reading lists are things, not a request
        self.hints, self.verbs = {}, set()   # what the HTTP method means -> positions; words for what can be done to one thing
        read = [[str(op.get(k) or "") for k in ("path", "operation_id", "summary")] + [" ".join(
            [op_key(op)[0], *map(str, as_list(op.get("tags"))), *(str(as_dict(p).get("name", "")) for p in as_list(op.get("params")))])]
            for op in ops]
        most = _fair([len(text) for row in read for text in row], READ_MAX)       # the longest texts give way first
        trim, kinds = lru_cache(maxsize=None)(stem), {}
        name_of = lru_cache(maxsize=None)(lambda seg: action_free(_HOLE.sub(" ", seg)))
        for pos, (op, texts) in enumerate(zip(ops, read)):
            method, (prefix, path) = op_key(op)[0], split_path(op.get("path", ""), origin_of)
            self.exact.setdefault((method, prefix, path), pos)
            holes, head = re.findall(_HOLE.pattern + "[^/]*", path), path.partition("/")[0]      # one per segment with holes
            if holes:
                self.shapes.setdefault((method, prefix, path.count("/"), None if _HOLE.search(head) else head), []).append(
                    (len(holes), pos, path))
            texts = [_end(texts[0], most), *(text[:min(most, len(text))] for text in texts[1:])]
            self._read_words(method, pos, [words(text, trim) for text in (*texts, _HOLE.sub(" ", texts[0]))])
            kinds.setdefault(tuple(filter(None, map(name_of, _end(path, most).split("/")))), []).append(pos)
        for rows in self.shapes.values():
            rows.sort()
        self.verbs -= self.paths
        self._name_kinds(ops, kinds)
        self.kin = {}            # meaning -> words of the map that share it
        for word in {**self.named, **self.other}:
            self.kin.setdefault(meaning(word), []).append(word)

    def _read_words(self, method: str, pos: int, texts: list) -> None:
        path, op_id, summary, rest, plain_path = texts
        for text in texts[:3]:
            self.lists.update(before for before, word in zip(text, text[1:]) if word == "list")
        if method == "GET":
            self.paths.update(plain_path)
        else:                                            # 'Renew a loan'
            self.verbs.update(summary[:1])
        for table, found in ((self.named, path + op_id + summary), (self.other, rest)):
            for word in dict.fromkeys(found):
                table.setdefault(word, []).append(pos)
        self.texts.append(" ".join(dict.fromkeys(sum(texts[:4], []))))
        self.path_words.append(len(set(path)))
        self.hints.setdefault(_HINTS.get(method), set()).add(pos)

    def lookup(self, method: str, path: str):
        method = str(method).upper()
        prefix, path = split_path(path, self.origin_of)
        if (method, prefix, path) in self.exact:
            return self.exact[method, prefix, path]
        found, segs, fits = [], path.split("/"), lru_cache(maxsize=None)(_fits)        # paths alike share their segments
        for head in (segs[0], None):                     # same first word, or a hole in first place
            found += next(([(holes, pos)] for holes, pos, pattern in self.shapes.get((method, prefix, len(segs) - 1, head), ())
                           if path.startswith(pattern.partition("{")[0]) and path.endswith(pattern.rpartition("}")[2])
                           and all(map(fits, pattern.split("/"), segs))), [])
        return min(found)[1] if found else None

    @staticmethod
    def _weight(place: int) -> float:
        """What is asked comes first in a sentence; what is said around it comes later."""
        return 1 / place

    def _name_kinds(self, ops: list, kinds: dict) -> None:
        """Kinds of data: '/orders', '/orders/{id}' and '/orders/create' are one, '/orders/{id}/notes' is one inside it.
        In sorted order a kind comes right after those it lies inside: one pass, no path is taken apart again."""
        self.kinds, self.kind_of = [], {}    # number of a kind -> positions of its operations, and back
        self.names, self.outer = {}, []      # words -> kinds called so in a path or a summary; kind -> the nearest around it
        self.deep, inside = [], []           # how deep a kind lies; those around the present one: (kind, number, words of their names)
        for number, (kind, rows) in enumerate(sorted(kinds.items())):
            while inside and kind[:len(inside[-1][0])] != inside[-1][0]:
                inside.pop()
            _, around, known = inside[-1] if inside else ((), -1, frozenset())
            self.kinds.append(rows)
            self.outer.append(around)
            self.deep.append(len(kind))
            self.kind_of.update(dict.fromkeys(rows, number))
            if kind and (len(rows) > 1 or op_key(ops[rows[0]])[0] == "GET"):       # a lone POST is a deed: 'approve'
                said = {tuple(w for w in nouns_of(ops[pos].get("summary") or "") if w not in known)
                        for pos in rows if op_key(ops[pos])[0] == "GET"}               # others may say 'Cập nhật' and no more
                called = {kind[-1]} | said - {()}
                for name in called:
                    self.names.setdefault(name, []).append(number)
                known = known.union(*called)
            inside.append((kind, number, known))

    def _present(self, query: str, asked: list, ranked: list) -> tuple:
        """(operations to show when a kind is named, whatever is wanted of it; all those about named kinds). First
        the whole kind, then what is about named kinds and matches one more word, then the other kinds named, then
        the rest. 'Notes of the order' goes two names deep into '/orders/{id}/notes', only one into '/orders'."""
        places = name_places(query, self.names)
        if not places:
            return set(), set()
        spots = {kind: places[name] for name in places for kind in self.names[name]}
        marks = [0] * (len(self.kinds) + 1)              # one more for the kinds with nothing around them, number -1
        for bit, name in enumerate(places):
            for kind in self.names[name]:
                marks[kind] |= 1 << bit
        for kind, outer in enumerate(self.outer):        # what is around a kind comes before it
            marks[kind] |= marks[outer]
        depth = [mark.bit_count() for mark in marks]
        ranked = ranked + sorted({pos for kind in spots for pos in self.kinds[kind]} - set(ranked))
        rank = {pos: place for place, pos in enumerate(ranked)}
        named = {kind for name in places for most in [max(map(depth.__getitem__, self.names[name]))]
                 for kind in self.names[name] if depth[kind] == most}
        inside = [False] * len(marks)
        for kind, outer in enumerate(self.outer):
            inside[kind] = kind in named or inside[outer]
        order = sorted(named, key=lambda kind: (-depth[kind], spots[kind], self.deep[kind], min(map(rank.get, self.kinds[kind]))))
        said = {meaning(word) for name in places for word in name}
        more = set().union(*(self._with(word, self.named) for word in set(map(meaning, asked)) - said - ACTIONS))
        near = set.intersection(*(self._with(word, self.named, self.other) for word in said)) & rank.keys()
        near |= {pos for pos in ranked if inside[self.kind_of[pos]]}
        deeds = near & more
        ranked.sort(key=lambda pos: (pos not in near, rank[pos]))
        whole = [sorted(self.kinds[kind], key=rank.get) for kind in order[:SHOWN]]
        shown = dict.fromkeys(chain(whole[0], (pos for pos in ranked if pos in deeds), *whole[1:], ranked))
        return set(list(shown)[:SHOWN]), near

    def _with(self, sense: str, *tables) -> set:
        """Positions of the operations that have a word of this meaning in one of the tables."""
        return {pos for word in self.kin.get(sense, ()) for table in tables for pos in table.get(word, ())}

    def _matches(self, word: str) -> tuple:
        """(positions with the word or a relative, those with it in the name, those with it only inside a longer word)."""
        if word == WHOLE:                            # any GET may be the list; one that says so is the better guess
            return self.hints.get(_HINTS["GET"], set()), set(), set()
        named = self._with(meaning(word), self.named)
        found = named | self._with(meaning(word), self.other)
        return found, named, {pos for pos in self.everyone - found if word in self.texts[pos]}

    def search(self, query: str, limit: int) -> list:
        """Best first. What the question seems to want only puts in order what _present has chosen."""
        asked = str(query)[:ASKED_MAX]
        usual, many = asked_words(asked, self.paths, self.verbs, self.lists.__contains__)
        if not usual:
            return list(range(min(limit, self.size)))
        exact, scored = self._typed_path(query), self._scored(usual)
        shown, near = (set(), set()) if exact else self._present(asked, usual, self._ranked(scored, exact))
        ranked = self._ranked(self._scored(many) if many else scored, exact, shown)
        return sorted(ranked, key=lambda pos: (pos not in shown, pos not in near))[:limit]

    def _scored(self, asked: list) -> tuple:
        """(operations with a word of the question, points of every operation: what it asks for, loose matches, words
        in the name rather than in tags, the very same word form)."""
        points, real, place, whole = [[0] * self.size for _ in range(4)], set(), 0, asked[0] == WHOLE
        for word in asked:
            found, named, inside = self._matches(word)
            if not (found or inside):
                continue                             # a word the map does not know says nothing
            place += 1
            real |= inside if word == WHOLE else found | inside      # the method alone never brings an operation in
            same, weight = self.named.get("list" if word == WHOLE else word, ()), self._weight(place)
            if whole and word.endswith("ed"):            # 'Mark a room as cleaned' is the very state asked for
                for pos in set(same) - self.hints.get(_HINTS["GET"], set()):
                    points[0][pos] += self._weight(1)    # as much as a list gets
            for column, rows in zip(points, (found | self.hints.get(meaning(word), set()), inside, named, same)):
                for pos in rows:
                    column[pos] += weight
        return real, points

    def _ranked(self, scored: tuple, exact: set, also=frozenset()) -> list:
        """What the question asks for, then words in the name, then the shorter path, then the very same word form,
        then loose matches, then the order of the file."""
        real, (asked_for, inside, named, same) = scored
        return [row[-1] for row in sorted((pos not in exact, -asked_for[pos], -named[pos], self.path_words[pos], -same[pos], -inside[pos], pos)
                                          for pos in real | exact | also)]

    def _typed_path(self, query: str) -> set:
        """Operations whose whole path was typed as the question, with or without the method."""
        text = str(query).split()[-1]
        place = split_path(text, self.origin_of)
        return {self.exact[(method, *place)] for method in self.methods if "/" in text and (method, *place) in self.exact}


class Loaded:
    def __init__(self, stamp, data: dict, origin_of=None):
        self.origin_of = origin_of
        self.stamp = stamp
        self.data = data
        self.ops = [op for op in data["operations"] if isinstance(op, dict)]
        self._index = None

    @property
    def index(self) -> Index:
        if self._index is None:
            self._index = Index(self.ops, self.origin_of)
        return self._index


class _Slimmer:
    """Copies of bodies without the words around the fields, sized to fit a number of bytes."""

    def __init__(self):
        self.leaves = {}         # thousands of equal leaves are one object
        self.sizes = {}          # written size of a name, which many bodies repeat

    def _size(self, name: str) -> int:
        if name not in self.sizes:
            self.sizes[name] = len(encode(name))
        return self.sizes[name]

    def copy(self, schema: dict, facts: tuple, room: float) -> dict:
        """Names and `facts`, top fields first, stopping at the first one that does not fit."""
        root = {k: schema[k] for k in facts if k in schema}
        room -= len(encode(root))
        queue = deque([(schema, root)])

        def child(sub, around: int):
            """The copy of a child, or None when it and the `around` bytes next to it do not fit."""
            nonlocal room
            sub = as_dict(sub)
            node = {k: sub[k] for k in facts if k in sub}
            simple = len(node) == 1 and isinstance(node.get("type"), str)
            if room < math.inf:
                room -= around + (len('{"type":}') + self._size(node["type"]) if simple else len(encode(node)))
            if room < 0:
                queue.clear()
                return None
            if "properties" in sub or "items" in sub or "anyOf" in sub:
                queue.append((sub, node))
            elif simple:
                return self.leaves.setdefault(node["type"], node)
            return node
        while queue:
            src, dst = queue.popleft()
            needed = {n for n in as_list(src.get("required")) if isinstance(n, str)}
            room -= len('"properties":{},"required":[],')
            kept = {}
            for name, sub in as_dict(src.get("properties")).items():
                written = self._size(name) + len(",")        # once as a field, once more when it is required
                node = child(sub, written + (written if name in needed else 0) + len(":"))
                if node is None:
                    break
                kept[name] = node
            if kept:
                dst["properties"] = kept
                if needed & kept.keys():
                    dst["required"] = [n for n in kept if n in needed]
            node = child(src["items"], len('"items":,')) if isinstance(src.get("items"), dict) else None
            if node is not None:
                dst["items"] = node
            for option in as_list(src.get("anyOf")):
                node = child(option, len('"anyOf":[],'))
                if node is None:
                    break
                dst.setdefault("anyOf", []).append(node)
        return root

    def wordless(self, op: dict) -> dict:
        """The operation with every field of its body but none of the descriptions."""
        body = op.get("body")
        if not isinstance(as_dict(body).get("schema"), dict):
            return op
        return {**op, "body": {**body, "schema": self.copy(body["schema"], ("type", "$ref", "enum"), math.inf)}}

    def shrink(self, body: dict, room: float) -> dict:
        """The body with as many fields as fit in `room` bytes."""
        if "schema" not in body:
            return {**body, "example": ""}
        around = len(encode({**body, "schema": None}))
        return {**body, "schema": self.copy(as_dict(body["schema"]), ("type", "$ref"), room - around)}


def _fair(sizes: list, room: int) -> float:
    """The common limit that lets all sizes fit: small ones stay whole, large ones are cut to it."""
    for place, size in enumerate(sorted(sizes)):
        share = max(room, 0) // (len(sizes) - place)
        if size > share:
            return share
        room -= size
    return math.inf


def _plain_params(op: dict) -> dict:
    """Parameters without their descriptions."""
    return {**op, "params": [{**p, "description": ""} if isinstance(p, dict) else p for p in as_list(op.get("params"))]}


def _cut_detail(op: dict, room: float, slimmer: _Slimmer) -> dict:
    """An operation whose parameters and body together fit in `room` bytes, each with a claim to half of it."""
    params, body = as_list(op.get("params")), op.get("body")
    used = _detail(op)
    if used <= room:
        return op
    if isinstance(body, dict):
        body = slimmer.shrink(body, max(room - used + len(encode(body)), room // DETAIL_SHARES))
    left, kept = room - len(encode(body)), []
    for param in params:
        left -= len(encode(param)) + len(",")
        if left < 0:
            break
        kept.append(param)
    return {**op, "params": kept, "body": body}


def _detail(op: dict) -> int:
    return len(encode(op.get("params"))) + len(encode(op.get("body")))


def trim(data: dict, ceiling: int) -> None:
    """Make the map fit under the ceiling: words go first, then fields and parameters, operations last."""
    data["truncated"] = True
    ops = [op for op in data["operations"] if isinstance(op, dict)]
    room = ceiling + len(",") - len(encode({**data, "operations": []}))      # the last operation has no comma
    slimmer = _Slimmer()

    def size(op):
        return len(encode(op)) + len(",")

    def limit():
        details = [_detail(op) for op in ops]
        return _fair(details, room - sum(size(op) - detail for op, detail in zip(ops, details)))
    level = limit()
    worded = [op if _detail(op) <= level else slimmer.wordless(op) for op in ops]
    if sum(map(size, worded)) > room:
        ops, worded = [_plain_params(op) for op in worded], None      # let go of the copies: memory is short
        level = limit()
        worded = [_cut_detail(op, level, slimmer) for op in ops]
    ops, keep = worded, set()
    for i in sorted(range(len(ops)), key=lambda i: (PRIORITY.get(ops[i].get("source"), len(PRIORITY)), i)):
        room -= size(ops[i])
        if room < 0:
            break
        keep.add(i)                                      # best-ranked operations, as many as fit
    data["operations"] = [op for i, op in enumerate(ops) if i in keep]


class MapStore:
    def __init__(self, data_dir, origin_of=None, cache_maps: int = CACHE_MAPS, max_file_bytes: int = MAX_FILE_BYTES):
        self.origin_of = origin_of
        self.dir = Path(data_dir) / "api_maps"
        self.lock = threading.RLock()       # shared by write, delete and the liveness check
        self.cache_maps = cache_maps
        self.max_file_bytes = max_file_bytes
        self._cache = OrderedDict()
        self._summaries = {}

    def file(self, conn_id: str) -> Path:
        return self.dir / f"{conn_id}.json"

    @staticmethod
    def _stamp(path: Path):
        try:
            info = path.stat()
        except OSError:
            return None
        return info.st_mtime_ns, info.st_size

    def load(self, conn_id, keep: bool = True):
        """The map of a connection, or None when absent, broken or the id is bad.
        keep=False reads without pushing a recently used map out of memory."""
        if not valid_id(conn_id):
            return None
        with self.lock:
            path = self.file(conn_id)
            stamp = self._stamp(path)
            if stamp is None:
                self._cache.pop(conn_id, None)
                return None
            hit = self._cache.get(conn_id)
            if hit is not None and hit[0] == stamp:
                self._cache.move_to_end(conn_id)
                return hit[1]
            loaded = None
            try:
                data = json.loads(path.read_bytes().decode("utf-8-sig", "replace"))
                if isinstance(data, dict) and isinstance(data.get("operations"), list):
                    loaded = Loaded(stamp, data, self.origin_of)
            except (OSError, ValueError, RecursionError):
                loaded = None
            if keep:
                self._remember(conn_id, stamp, loaded)
            return loaded

    def _remember(self, conn_id: str, stamp, loaded) -> None:
        self._cache[conn_id] = (stamp, loaded)
        self._cache.move_to_end(conn_id)
        while len(self._cache) > self.cache_maps:
            self._cache.popitem(last=False)

    def _retry(self, action) -> None:
        """Windows keeps a file busy for a moment after a scan or a read. Every wait is as long as the time
        lost before it: a short hold costs little, a long one few tries."""
        started = time.perf_counter()
        while True:
            try:
                return action()
            except PermissionError:
                lost = time.perf_counter() - started
                if lost >= BUSY_TOTAL_S:
                    raise
                time.sleep(min(lost, BUSY_TOTAL_S - lost))

    def _spill(self, target: Path, data: dict) -> bool:
        """Write the map operation by operation; False as soon as it passes the ceiling."""
        size = 0
        with target.open("wb") as handle:
            for piece in pieces(data):
                size += len(piece)
                if size > self.max_file_bytes:
                    return False
                handle.write(piece)
        return True

    def write(self, conn_id: str, data: dict, index=None, last_check=None) -> None:
        """last_check runs just before the new file takes the place of the old one; it raises to stop."""
        with self.lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            path = self.file(conn_id)
            tmp = path.with_name(path.name + ".tmp")
            try:
                if not self._spill(tmp, data):
                    trim(data, self.max_file_bytes)
                    self._spill(tmp, data)
                if last_check:
                    last_check()
                self._retry(lambda: os.replace(tmp, path))
            finally:
                if tmp.exists():
                    tmp.unlink()
            loaded = Loaded(self._stamp(path), data, self.origin_of)
            if index is not None and len(loaded.ops) == index.size:
                loaded._index = index
            self._remember(conn_id, loaded.stamp, loaded)
            self._summaries.pop(conn_id, None)

    def delete(self, conn_id) -> bool:
        if not valid_id(conn_id):
            return False
        with self.lock:
            path = self.file(conn_id)
            existed = path.exists()
            for target in (path, path.with_name(path.name + ".tmp")):
                if target.exists():
                    self._retry(target.unlink)
            self._cache.pop(conn_id, None)
            self._summaries.pop(conn_id, None)
            return existed

    def summary(self, conn_id):
        """Small facts for the status route; survives eviction of the map itself."""
        if not valid_id(conn_id):
            return None
        with self.lock:
            stamp = self._stamp(self.file(conn_id))
            kept = self._summaries.get(conn_id)
            if stamp is not None and kept is not None and kept[0] == stamp:
                return kept[1]
            loaded = self.load(conn_id, keep=False)
            if loaded is None:
                self._summaries.pop(conn_id, None)
                return None
            self._summaries[conn_id] = (loaded.stamp, summarize(loaded))
            return self._summaries[conn_id][1]


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _number(value) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def summarize(loaded: Loaded) -> dict:
    data, by_source = loaded.data, {}
    for op in loaded.ops:
        source = _text(op.get("source")) or "openapi"
        by_source[source] = by_source.get(source, 0) + 1
    auth = as_dict(data.get("auth"))
    sources = [s for s in as_list(data.get("sources")) if isinstance(s, dict)]
    return {
        "exists": True,
        "operations": len(loaded.ops),
        "by_source": by_source,
        "verified": sum(1 for op in loaded.ops if op.get("verified")),
        "kind": _text(data.get("kind")),
        "title": _text(data.get("title")),
        "source_url": _text(sources[-1].get("url")) if sources else "",
        "truncated": data.get("truncated") is True,
        "auth_style": _text(auth.get("style")),
        "auth_applied": auth.get("apply") is True and bool(_text(auth.get("style"))),
        "auth_note": _text(auth.get("note")),
        "updated_at": _number(data.get("updated_at")),
    }
