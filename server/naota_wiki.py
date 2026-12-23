"""naota_wiki: find and read the right passages of a brain's knowledge base.

Public surface: NAME, DESCRIPTION, PARAMETERS, is_enabled(), run().
Importing this module opens no file and creates no database.
"""
from __future__ import annotations

import difflib
import os
import sqlite3
import time
from collections import Counter
from contextlib import closing

import wiki_store as ws
import wiki_text as wt

NAME = "naota_wiki"
ENV_FLAG = "NAOTA_WIKI_RECALL"
MIN_CHARS, MAX_CHARS = 1500, 24000  # contract
DEFAULT_CHARS = {"search": 6000, "read": 8000, "map": 1500}  # contract
DEFAULT_LIMIT, MAX_LIMIT = 8, 20  # contract
CHARS_PER_NAME = 125  # contract: 12 names a line at 1500, 48 at 6000
LINK_NAMES = 10  # contract: names on "Links to" and "Linked from"
FEW = 7  # related pages and name suggestions
OMIT_NAMED = 3  # omitted passages named in the notice, which must stay short
INTRO_MAX = 300  # lead text of an outline
AROUND = 1  # passages shown on each side of the one that was opened

DESCRIPTION = (
    "Search and read the owner's knowledge base (wiki and sources notes). Use it instead of "
    "reading the index and opening whole pages. Read-only. "
    "op=search: query (+limit) gives the best passages with page, lines and an id. "
    "op=read: id gives that passage with the text around it; page (+section) gives a page, "
    "one section, or the outline of a long page. "
    "op=map: counts, most linked pages, folders, unlinked pages, broken links. "
    "max_chars caps the reply."
)
PARAMETERS = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": ["search", "read", "map"],
               "description": "search (default), read or map."},
        "query": {"type": "string",
                  "description": "search: question or keywords; accents and case do not matter."},
        "id": {"type": "integer", "description": "read: passage id from a search result."},
        "page": {"type": "string",
                 "description": "read: page name, path, or [[Name#Section]]."},
        "section": {"type": "string",
                    "description": "read: heading to return alone, with its subsections."},
        "limit": {"type": "integer", "description": "search: passages wanted, 1-20, default 8."},
        "max_chars": {"type": "integer",
                      "description": "Reply cap, 1500-24000. Default: search 6000, read 8000, map 1500."},
    },
    "required": [],
}

_GAP = "\n\n"  # between the passages of a search reply
_FALLBACK = " Use naota_read_file and naota_search_files instead."
_EMPTY = "The knowledge base is empty: this brain has no notes in its wiki or sources folders yet."


def is_enabled() -> bool:
    """Read on every call so a changed .env needs no reload of this module."""
    return os.environ.get(ENV_FLAG, "").strip().lower() not in ("0", "false", "no", "off")


def run(brain_dir, params, state_dir) -> str:
    """Answer one tool call with plain text. Never raises."""
    try:
        args = params if isinstance(params, dict) else {}
        return _run(str(brain_dir or ""), args, str(state_dir or ""))
    except Exception as exc:  # the caller must get text, whatever broke
        return f"ERROR: the wiki index cannot be used ({type(exc).__name__}: {exc}).{_FALLBACK}"


def _run(brain_dir: str, params: dict, state_dir: str) -> str:
    op = str(params.get("op") or "search").strip().lower() or "search"
    if op not in _OPS:
        return "ERROR: unknown op. Use op=search, op=read or op=map."
    if not is_enabled():
        return f"ERROR: {NAME} is turned off by {ENV_FLAG}."
    if not brain_dir or not os.path.isdir(brain_dir):
        return "ERROR: the brain folder does not exist, so nothing was searched."
    budget = _number(params.get("max_chars"), DEFAULT_CHARS[op], MIN_CHARS, MAX_CHARS)
    if op == "search" and not wt.words(_text(params.get("query"))):
        return "ERROR: op=search needs query: the words to look for."
    if op == "read" and not _text(params.get("id")) and not _text(params.get("page")):
        return "ERROR: op=read needs id (from a search result) or page (a page name)."
    until = time.monotonic() + ws.WAIT_SECONDS
    for attempt in range(ws.ATTEMPTS):
        try:
            view, job = ws.ready(state_dir, brain_dir, until)
            if view is None:
                return _not_yet(job)
            with closing(ws.open_db(state_dir, ws.READ_SECONDS)) as conn:
                conn.execute("BEGIN")  # one moment of the index, even if another chat writes now
                if not ws.holds(conn, view):
                    continue  # the file was replaced a moment ago
                pages = ws.Pages(conn, view.brain)
                if not len(pages):
                    return _EMPTY
                return _OPS[op](conn, view, pages, params, budget)
        except sqlite3.OperationalError:
            raise  # locked, read-only, disk full
        except sqlite3.DatabaseError:
            if attempt == ws.ATTEMPTS - 1:
                raise
            ws.wipe(state_dir)  # damaged while in use: rebuild
    raise sqlite3.OperationalError("no index")


def _not_yet(job: ws.Job) -> str:
    """The index is not complete: say so, and give no results from half of it."""
    far = (f"{job.done} of {job.total} notes are ready" if job.total else "the notes are still being counted")
    return (f"NOT SEARCHED YET: the knowledge base is still being indexed, {far}. This does not mean that "
            f"it lacks the answer. The work goes on by itself; call {NAME} again in a few minutes and tell "
            f"the owner so. Until then use naota_search_files.")


# ---------------------------------------------------------------- small helpers

def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _number(value, default: int, low: int, high: int) -> int:
    """A sane integer from whatever the model sent; out of range goes to the nearest bound."""
    if isinstance(value, bool):
        return default
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return default
    if not isinstance(value, (int, float)) or value != value:
        return default
    return int(max(low, min(high, value)))


def _span(first: int, last: int) -> str:
    return f"line {first}" if first == last else f"lines {first}-{last}"


def _listing(label: str, items: list, max_names: int, max_len=None, sep: str = ", "):
    """One line 'label (total): a, b (+N more)'. Returns (line, True if names were left out)."""
    total = len(items)
    if not total:
        return f"{label}: none", False
    shown = min(total, max_names)
    while True:
        more = total - shown
        line = f"{label} ({total}): {sep.join(items[:shown])}" + (f" (+{more} more)" if more else "")
        if shown == 0 or max_len is None or len(line) <= max_len:
            return line, bool(more)
        shown -= 1


def _similar(pages: ws.Pages, wanted: str) -> list[str]:
    """Paths of notes whose name is near the wanted text: contained, holding every wanted word, or a typo away."""
    want = wt.squash(wanted)
    if not want:
        return []
    terms = {ask.term for ask in wt.asks(wanted)}
    names: dict[str, list[str]] = {}
    for fid in pages.path:
        names.setdefault(wt.squash(pages.title(fid)), []).append(pages.path[fid])
    names.pop("", None)
    ranked = [name for name in names if f" {want} " in f" {name} " or f" {name} " in f" {want} "]
    ranked += [name for name in names
               if name not in ranked and terms and terms <= set(name.split())]
    ranked += [name for name in difflib.get_close_matches(want, list(names), n=FEW)
               if name not in ranked]
    return [path for name in ranked for path in names[name]][:FEW]


def _clipped(head: str, lines: list, first_no: int, path: str, budget: int, tail: str) -> str:
    """head + lines + tail. Too long: stop at a line end and say where and how to go on."""
    whole = "\n".join([head, *lines] + ([tail] if tail else []))
    if len(whole) <= budget:
        return whole
    last_no = first_no + len(lines) - 1
    need = (f"max_chars={len(whole)} returns all of it" if len(whole) <= MAX_CHARS
            else "no max_chars returns all of it")

    def notice(stop: int, inside: bool) -> str:
        go_on = f'naota_read_file path="{path}" offset={stop + 1}'
        if inside:
            return (f"[Cut inside line {stop}, which alone is longer than max_chars; {last_no - stop} "
                    f"lines follow. Rest of that line: op=search with words you expect there. "
                    f"Following lines: {go_on}. Otherwise {need}.]")
        return (f"[Cut after line {stop}: {last_no - stop} more lines are not shown. "
                f"Continue: {go_on}. Otherwise {need}.]")

    for guess in (False, True):  # room is what the cap leaves after the notice itself
        room = budget - len("\n".join([head, "", notice(last_no, guess), tail]))
        text, taken, inside = wt.clip_lines(lines, room)
        if inside == guess:
            break
    stop = first_no + taken - (0 if inside else 1)
    return "\n".join([head, text, notice(stop, inside)] + ([tail] if tail else []))


# ---------------------------------------------------------------- search

def _search(conn, view: ws.View, pages: ws.Pages, params: dict, budget: int) -> str:
    query = _text(params.get("query"))
    limit = _number(params.get("limit"), DEFAULT_LIMIT, 1, MAX_LIMIT)
    hits = ws.search(conn, view.brain, query, limit, pages)
    if not hits:
        near = _similar(pages, query)
        return "\n".join(
            ["No passage in the knowledge base matches these words."]
            + (["Pages with a similar name: " + "; ".join(near) + "."] if near else [])
            + ["Try other words (a synonym, fewer words) or op=map to see what exists. If it is "
               "still not there, tell the owner plainly that the knowledge base does not cover "
               "this yet; do not make something up."]
        )
    blocks = []
    for number, hit in enumerate(hits, 1):
        where = pages.path[hit.file] + (f" > {hit.head}" if hit.head else "")
        blocks.append(f"[{number}] id {hit.id} | {where} | {_span(hit.first, hit.last)}\n{hit.body}")
    head = (f"{len(hits)} passages, best first. More around one: op=read id=<id>. "
            f"A whole page: op=read page=<path>.")
    related = _related(ws.Graph(conn, view.brain, pages), pages, {hit.file for hit in hits})
    tail = ("Pages linked with these: " + ", ".join(related) + ".") if related else ""
    fixed = len(_GAP.join([head, tail] if tail else [head]))
    shown = 0
    used = fixed
    for block in blocks:
        if shown and used + len(_GAP + block) > budget:
            break  # the best passage is always kept, even over the cap
        used += len(_GAP + block)
        shown += 1
    parts = [head, *blocks[:shown]] + ([tail] if tail else [])
    if shown < len(blocks):
        full = fixed + sum(len(_GAP + block) for block in blocks)
        left = hits[shown:]
        named = ", ".join(f"{pages.title(hit.file)} (id {hit.id})" for hit in left[:OMIT_NAMED])
        more = f" and {len(left) - OMIT_NAMED} more" if len(left) > OMIT_NAMED else ""
        need = (f"max_chars={full} returns all" if full <= MAX_CHARS
                else "no max_chars returns all: narrow the query or lower limit")
        parts.append(f"Omitted to fit max_chars={budget}: {len(left)} passages: {named}{more}. "
                     f"Read one by id, or {need}.")
    return _GAP.join(parts)


def _related(graph: ws.Graph, pages: ws.Pages, hit_files: set) -> list[str]:
    """Pages linked to or from the hit pages; those tied to more hits first, wiki before sources."""
    ties: Counter = Counter()
    for fid in sorted(hit_files):
        for other in graph.out.get(fid, set()) | graph.inbound.get(fid, set()):
            if other not in hit_files:
                ties[other] += 1
    order = sorted(ties, key=lambda fid: (-ties[fid], pages.kind[fid], pages.path[fid]))
    return [pages.title(fid) for fid in order[:FEW]]


# ---------------------------------------------------------------- read

def _read(conn, view: ws.View, pages: ws.Pages, params: dict, budget: int) -> str:
    if _text(params.get("id")):  # id wins over page
        return _read_passage(conn, view, pages, params.get("id"), budget)
    return _read_page(conn, view, pages, params, budget)


def _read_passage(conn, view: ws.View, pages: ws.Pages, raw_id, budget: int) -> str:
    cid = _number(raw_id.lstrip("# ") if isinstance(raw_id, str) else raw_id, 0, 0, ws.MAX_ID)
    hit = ws.chunk_by_id(conn, view.brain, cid) if cid else None
    if hit is None or hit.file not in pages.path:
        return ("ERROR: no passage has that id in this knowledge base (the note may have changed "
                "since the search). Run op=search again.")
    rows = ws.chunks_of_file(conn, view.brain, hit.file)
    at = next(index for index, row in enumerate(rows) if row.id == hit.id)
    path = pages.path[hit.file]
    where = path + (f" > {hit.head}" if hit.head else "")

    def render(lo: int, hi: int) -> str:
        parts = [f"PASSAGE id {hit.id} | {where} | {_span(hit.first, hit.last)} | "
                 f"shown: {_span(rows[lo].first, rows[hi].last)}"]
        if lo < at:
            parts.append(f"--- before ({_span(rows[lo].first, rows[at - 1].last)})")
            parts.extend(row.body for row in rows[lo:at])
        parts.append(f"--- passage ({_span(hit.first, hit.last)})\n{hit.body}")
        if hi > at:
            parts.append(f"--- after ({_span(rows[at + 1].first, rows[hi].last)})")
            parts.extend(row.body for row in rows[at + 1:hi + 1])
        more = []
        if lo > 0:
            more.append(f"earlier text: op=read id={rows[lo - 1].id}")
        if hi < len(rows) - 1:
            more.append(f"later text: op=read id={rows[hi + 1].id}")
        more.append(f'whole page: op=read page="{path}"')
        return "\n".join(parts) + "\nMore: " + "; ".join(more) + "."

    lo = hi = at
    for _ in range(AROUND):  # the cap is a ceiling, not a size to fill
        if lo > 0 and len(render(lo - 1, hi)) <= budget:
            lo -= 1
        if hi < len(rows) - 1 and len(render(lo, hi + 1)) <= budget:
            hi += 1
    return _with_links(render(lo, hi), _links(ws.Graph(conn, view.brain, pages), pages, hit.file), budget)


def _links(graph: ws.Graph, pages: ws.Pages, fid: int) -> list:
    """What the page links to and what links to it, as (label, names); empty lists left out."""
    outs = sorted({pages.title(dst) for dst in graph.out.get(fid, ())}
                  | {wt.nfc(raw) for raw in graph.loose.get(fid, ())}, key=wt.fold)
    ins = sorted({pages.title(src) for src in graph.inbound.get(fid, ())}, key=wt.fold)
    return [pair for pair in (("Links to", outs), ("Linked from", ins)) if pair[1]]


def _with_links(text: str, links: list, budget: int) -> str:
    """Add the link lists in the room the text leaves; the text itself never gives way."""
    for left, (label, names) in zip(range(len(links), 0, -1), links):
        room = (budget - len(text)) // left - 1
        line, _ = _listing(label, names, LINK_NAMES, room)
        if len(line) <= room:
            text += "\n" + line
    return text


def _page_ref(value) -> tuple[str, str]:
    """Name and section from 'Name', 'dir/Name.md', '[[Name|shown]]' or '[[Name#Section]]'."""
    ref = _text(value)
    if ref.startswith("!"):
        ref = ref[1:]
    if ref.startswith("[[") and ref.endswith("]]"):
        ref = ref[2:-2]
    name, _, anchor = ref.split("|", 1)[0].partition("#")
    return name.strip(), anchor.strip()


def _read_page(conn, view: ws.View, pages: ws.Pages, params: dict, budget: int) -> str:
    name, anchor = _page_ref(params.get("page"))
    ids = pages.find(wt.link_key(name)) if name else []
    if not ids:
        near = _similar(pages, name)
        return ("ERROR: no page with that name in the knowledge base."
                + (" Close names: " + "; ".join(near) + "." if near else "")
                + " Find the right name with op=search or op=map.")
    twins = ""
    if len(ids) > 1:
        wiki = [fid for fid in ids if pages.kind[fid] == ws.WIKI]
        if len(wiki) != 1:
            line, _ = _listing("ERROR: several notes have that name; give the path of one",
                               [pages.path[fid] for fid in ids], len(ids), budget, "; ")
            return line
        twins, _ = _listing("Same name elsewhere, not shown",
                            [pages.path[fid] for fid in ids if fid != wiki[0]], LINK_NAMES, None, "; ")
        ids = wiki
    fid = ids[0]
    path = pages.path[fid]
    full = os.path.join(view.brain_dir, *pages.disk[fid].split("/"))
    try:
        if not ws.inside(full, view.root):
            raise OSError("outside the brain")
        note = wt.parse(ws.read_text(full))
    except OSError:
        return f'ERROR: page "{path}" cannot be read right now.'
    links = _links(ws.Graph(conn, view.brain, pages), pages, fid)
    section = _text(params.get("section")) or anchor
    if section:
        return _read_section(note, path, section, budget, links)
    tail = "\n".join([_listing(label, names, LINK_NAMES)[0] for label, names in links]
                     + ([twins] if twins else []))
    chars = sum(len(line) + 1 for line in note.lines)
    head = f"PAGE {path} | {len(note.lines)} lines, {chars} chars"
    whole = len(head) + chars + len(tail) + 1
    if whole <= budget or not note.headings:
        return _clipped(head, note.lines, 1, path, budget, tail)
    return _outline(note, path, head, tail, budget, whole)


def _read_section(note: wt.Note, path: str, section: str, budget: int, links: list) -> str:
    if not note.headings:
        return f'ERROR: page "{path}" has no sections. Read it without section.'
    want = wt.squash(section)
    found = [h for h in note.headings if wt.squash(h.title) == want]
    if not found:  # part of a name is enough when it points at one section only
        found = [h for h in note.headings if want and want in wt.squash(h.title)]
    if len(found) != 1:
        lead = (f'ERROR: that section name fits several sections of "{path}"; use one of' if found
                else f'ERROR: no section like that in "{path}". It has')
        pool = found or note.headings
        rows = [f"{h.raw} (line {h.line})" for h in pool]
        return _listing(lead, rows, len(rows), budget, "; ")[0]
    heading = found[0]
    end = wt.section_end(note, heading)
    head = f"SECTION {heading.raw} | {path} | {_span(heading.line, end)} of {len(note.lines)}"
    lines = note.lines[heading.line - 1:end]
    if len("\n".join([head, *lines])) > budget:  # cut anyway: keep room to say that links exist
        room = budget - sum(len("\n" + _listing(label, names, 0)[0]) for label, names in links)
    else:
        room = budget
    return _with_links(_clipped(head, lines, heading.line, path, room, ""), links, budget)


def _intro(note: wt.Note, path: str) -> tuple[int, int]:
    """Line range of the lead text: before the first section, where '# Page name' is no section."""
    first = note.headings[0]
    if any(line.strip() for line in note.lines[note.body_start:first.line - 1]):
        return note.body_start, first.line - 1
    alone = [h.level for h in note.headings].count(1) == 1
    if first.level == 1 and (alone or wt.squash(first.title) == wt.squash(wt.title_of(path))):
        return first.line, note.headings[1].line - 1 if len(note.headings) > 1 else len(note.lines)
    return first.line - 1, first.line - 1


def _outline(note: wt.Note, path: str, head: str, tail: str, budget: int, whole: int) -> str:
    """A long page with headings: lead text and the list of sections with their cost."""
    need = (f"max_chars={whole} returns the whole page" if whole <= MAX_CHARS
            else "No max_chars returns the whole page")
    parts = [f"{head}. Too long for max_chars={budget}, so the text is NOT shown: this is the "
             f'outline. Open one part: op=read page="{path}" section="<heading>". {need}.']
    lo, hi = _intro(note, path)
    while lo < hi and not note.lines[lo].strip():
        lo += 1
    while hi > lo and not note.lines[hi - 1].strip():
        hi -= 1
    if hi > lo:
        text, taken, inside = wt.clip_lines(note.lines[lo:hi], INTRO_MAX)
        partial = ", beginning only" if inside or taken < hi - lo else ""
        parts.append(f"Intro ({_span(lo + 1, hi)}{partial}):\n{text}")
    sums = [0]
    for line in note.lines:
        sums.append(sums[-1] + len(line) + 1)
    rows_all = []
    for heading in note.headings:
        end = wt.section_end(note, heading)
        size = sums[end] - sums[heading.line - 1]
        rows_all.append((heading.level, f"{heading.raw} | {_span(heading.line, end)} | {size} chars"))

    def label(count: int) -> str:
        return (f"Sections ({count} of {len(rows_all)} headings listed; file lines; "
                f"size includes subsections):")

    room = budget - len("\n".join([*parts, label(len(rows_all)), tail]))
    rows: list[str] = []
    for depth in sorted({level for level, _ in rows_all}, reverse=True):
        rows = [row for level, row in rows_all if level <= depth]
        if sum(len(row) + 1 for row in rows) <= room:
            break  # deepest level of headings that still fits
    else:
        rows = rows[:wt.clip_lines(rows, room)[1]]
    return "\n".join(parts + [label(len(rows)), *rows] + ([tail] if tail else []))


# ---------------------------------------------------------------- map

def _map(conn, view: ws.View, pages: ws.Pages, params: dict, budget: int) -> str:
    graph = ws.Graph(conn, view.brain, pages)
    wiki = [fid for fid in pages.path if pages.kind[fid] == ws.WIKI]
    out = [f"KNOWLEDGE BASE MAP: {len(wiki)} wiki pages, {len(pages) - len(wiki)} source notes, "
           f"{graph.link_count()} links between notes."]
    if view.left_out:
        out.append(f"PARTIAL: {view.left_out} notes beyond the {ws.MAX_NOTES}-note limit are not "
                   f"indexed (sources are left out first).")
    if view.skipped:
        out.append(f"Not indexed: {view.skipped} notes that are unreadable or larger than "
                   f"{ws.MAX_FILE_BYTES // 2 ** 20} MB.")
    hubs = sorted(graph.inbound, key=lambda fid: (-len(graph.inbound[fid]), pages.path[fid]))
    folders = Counter("/".join(pages.path[fid].split("/")[:-1][:2]) for fid in pages.path)
    orphans = sorted((pages.title(fid) for fid in wiki if not graph.inbound.get(fid)), key=wt.fold)
    broken = []
    if graph.missing:  # only now look at the rest of the brain, and only at names
        names = ws.brain_file_names(view.brain_dir)
        broken = [(wt.nfc(raw), count) for key, (raw, count) in graph.missing.items()
                  if not ws.exists_in_brain(key, names)]
        broken.sort(key=lambda item: (-item[1], wt.fold(item[0])))
    lists = [
        ("Most linked, with links in", [f"{pages.title(fid)} ({len(graph.inbound[fid])})" for fid in hubs]),
        ("Folders, with notes", [f"{name} ({count})" for name, count in
                             sorted(folders.items(), key=lambda item: (-item[1], item[0]))]),
        ("Wiki pages nothing links to", orphans),
        ("Broken links, with times seen", [f"{raw} ({count})" for raw, count in broken]),
    ]
    hint = (f"Lists are cut to fit max_chars={budget}; a larger max_chars (up to {MAX_CHARS}) "
            f"lists more names.")
    room = budget - sum(len(line) + 1 for line in out) - len(hint) - 1
    any_cut = False
    for index, (label, items) in enumerate(lists):
        # Short lines leave their unused share to the lines after them.
        line, cut = _listing(label, items, budget // CHARS_PER_NAME, room // (len(lists) - index))
        room -= len(line) + 1
        any_cut = any_cut or cut
        out.append(line)
    return "\n".join(out + ([hint] if any_cut else []))


_OPS = {"search": _search, "read": _read, "map": _map}
