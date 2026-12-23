"""Background strip for the chat frame, promise detection, and the honest line.

Pure functions: no disk, no network, no model. The caller passes every piece of data in.
Public surface: background, has_backing, own_words, find_promise, honest_line, after_turn,
register_language, Pack, Promise.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Mapping

OPEN = ("triage", "todo", "ready", "running", "review", "blocked")
WAITING = ("triage", "todo", "ready")
LIMIT = 12           # as in 1.177.0: the strip draws four cards and counts the rest
TITLE_MAX = 160      # as in 1.177.0
STALL_FRESH = 86400  # seconds a queued task still counts as "just handed over"; one day, as in 1.177.0
TONED_RATIO = 0.2    # share of accented words above which a reply is "typed with accents"
_FALLBACK = {"task": ("Việc", "Task"), "loop": ("Việc lặp", "Loop"),
             "reminder": ("Lịch hẹn", "Reminder"), "job": ("Lệnh chạy ngầm", "Background command")}


# ---------------------------------------------------------------- background strip

def _txt(v) -> str:
    if isinstance(v, str):
        return v
    return "" if v is None or isinstance(v, (bool, dict, list, tuple, set)) else str(v)


def _ts(v) -> int:
    """Unix seconds from whatever the store holds; 0 when unknown."""
    if isinstance(v, str):
        try:
            v = float(v)
        except ValueError:
            try:
                v = datetime.fromisoformat(v.strip().replace("Z", "+00:00")).timestamp()
            except ValueError:
                return 0
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not (0 < v < 1e15):
        return 0
    return int(v / 1000 if v > 1e11 else v)  # above 1e11 it can only be milliseconds


def _on(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "false", "off", "no")
    return bool(v)


def _rows(v) -> list:
    return [r for r in v if isinstance(r, Mapping)] if isinstance(v, (list, tuple)) else []


def _title(kind: str, ident: str, pick, *candidates) -> str:
    for c in candidates:
        t = " ".join(_txt(c).split())
        if t:
            return t[:TITLE_MAX]
    vi, en = _FALLBACK[kind]
    return (_choose(pick, vi, en) + " " + ident).strip()


def _choose(pick, vi: str, en: str) -> str:
    if pick is None:
        return vi
    try:
        out = pick(vi, en)
    except Exception:  # a broken wiring must not take the strip down
        return vi
    return out if isinstance(out, str) and out else vi


def _collect(tasks, loops, running_loops, reminders, jobs, orchestration, chat_id, now, pick):
    """Every item of every source, each with a private rank: 0 running, 1 stalled, 2+ waiting."""
    auto = _txt(orchestration).strip() == "auto"
    me = chat_id if isinstance(chat_id, str) else ""
    now = _ts(now)
    live = {_txt(s) for s in running_loops} if isinstance(running_loops, (list, tuple, set)) else set()
    out = []

    def add(kind, ident, owner, status, at, rank, names, **extra):
        ident = _txt(ident).strip()
        out.append({"kind": kind, "id": ident, "title": _title(kind, ident, pick, *names),
                    "status": status, "mine": bool(me) and owner == me, "at": at,
                    "stalled": rank == 1, **extra, "_rank": rank})

    for t in _rows(tasks):
        status = _txt(t.get("status")).strip().lower()
        if status not in OPEN:
            continue
        born = _ts(t.get("created_at")) or _ts(t.get("updated_at"))
        fresh = not born or not now or now - born <= STALL_FRESH  # unknown age counts as new
        stalled = status in WAITING and not auto and fresh
        rank = 0 if status == "running" else 1 if stalled else 2
        add("task", t.get("id"), t.get("chat_id"), status,
            _ts(t.get("updated_at")) or _ts(t.get("created_at")), rank, (t.get("title"),))
    for lp in _rows(loops):
        slug = _txt(lp.get("slug")).strip()
        running = bool(slug) and slug in live
        if running or _on(lp.get("enabled")):
            add("loop", slug, lp.get("owner_chat"), "running" if running else "enabled", 0,
                0 if running else 4, (lp.get("name"), slug))
    for r in _rows(reminders):
        add("reminder", r.get("id"), r.get("chat_id"), "pending", _ts(r.get("due_at")), 3,
            (r.get("label"), r.get("text")), due=_txt(r.get("due_human")).strip())
    for j in _rows(jobs):
        add("job", j.get("id"), j.get("chat_id"), "running", _ts(j.get("bat_dau")), 0,
            (j.get("mo_ta"),))
    return out, auto


def _order(it):
    # Reminders read soonest first, everything else newest first.
    return it["at"] if it["kind"] == "reminder" else -it["at"]


def background(*, tasks=(), loops=(), running_loops=(), reminders=(), jobs=(), voice=(),
               orchestration="", chat_id="", now=0, limit=LIMIT, pick=None) -> dict:
    """Payload of GET /background. `now` is Unix seconds; `pick(vi, en)` words nameless items."""
    items, _ = _collect(tasks, loops, running_loops, reminders, jobs, orchestration, chat_id, now, pick)
    limit = limit if isinstance(limit, int) and not isinstance(limit, bool) and limit >= 0 else LIMIT
    # Keep by importance first, so a cut never drops what makes the strip show (H3) ...
    kept = sorted(items, key=lambda i: (i["_rank"], not i["mine"], _order(i)))[:limit]
    # ... then hand them over in drawing order: this chat first.
    kept.sort(key=lambda i: (not i["mine"], i["_rank"], _order(i)))
    running = sum(i["_rank"] == 0 for i in items)
    stalled = sum(i["stalled"] for i in items)
    return {
        "ok": True, "count": len(items), "mine_count": sum(i["mine"] for i in items),
        "running_count": running, "stalled_count": stalled,
        "voice_count": len(voice) if isinstance(voice, (list, tuple, set)) else 0,
        "level": "run" if running else "stall" if stalled else "idle",
        "orchestration": _txt(orchestration).strip(),
        "items": [{k: v for k, v in i.items() if k != "_rank"} for i in kept],
        "truncated": len(items) - len(kept),
    }


def has_backing(*, tasks=(), loops=(), running_loops=(), reminders=(), jobs=(),
                orchestration="", **_unused) -> bool:
    """H10: will anything speak up by itself after this turn? Looks at all the data."""
    items, auto = _collect(tasks, loops, running_loops, reminders, jobs, orchestration, "", 0, None)
    return any(i["_rank"] == 0 or i["kind"] in ("loop", "reminder")
               or (auto and i["status"] in WAITING) for i in items)


# ---------------------------------------------------------------- the reply's own words

_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?(?:^[ \t]*\1[`~]*[ \t]*$|\Z)", re.S | re.M)
_HTML_CODE = re.compile(r"<(pre|code)\b.*?(?:</\1\s*>|\Z)", re.S | re.I)
_TICK = re.compile(r"(`+)[^\n]*?\1")
_SPLIT = re.compile(r"(?<=[.!?…:])\s+|\s*\n\s*")
_WORD = re.compile(r"[^\W\d_]+")
_MARKS = {c: None for c in range(0x300, 0x370)}
_MARKS.update({ord("đ"): "d", ord("’"): "'", ord("‘"): "'"})
for _c in range(0xC0, 0x1EFA):  # precomposed Latin letters fold through one C-level translate
    _base = unicodedata.normalize("NFD", chr(_c))[0]
    if _base.isascii() and _base.isalpha():
        _MARKS[_c] = _base.lower()


def _fold(s: str) -> str:
    return s.translate(_MARKS)


def _own(reply) -> str:
    """The assistant's own words, lowercase, accents kept: code blocks and code spans removed."""
    text = _txt(reply)
    text = _HTML_CODE.sub("\n", _FENCE.sub("\n", text))
    return unicodedata.normalize("NFC", _TICK.sub(" ", text).lower())


def own_words(reply) -> str:
    """H18: own words only, lowercase, no accents (d for đ), single spaces."""
    return " ".join(_fold(_own(reply)).split())


# ---------------------------------------------------------------- promise detection

@dataclass(frozen=True)
class Promise:
    found: bool
    pattern: str = ""  # "<lang>.<rule>", for the event log (H9)

    def __bool__(self) -> bool:
        return self.found


@dataclass(frozen=True)
class Pack:
    """One language. rules: (name, regex, needs_running_context). A regex may carry a group
    named `no`: a match in which that group took part is a look-alike and is skipped."""
    rules: tuple
    ongoing: re.Pattern          # "something is still running", context for the loose rules
    veto: re.Pattern             # anywhere in the sentence: no rule may fire
    veto_after: re.Pattern       # from the match onwards: this match is dropped
    prepare: Callable[[str, bool], str] = lambda toned, marked: _fold(toned)


LANGS: dict[str, Pack] = {}


def register_language(code: str, pack: Pack) -> None:
    """Add or replace a language without touching the engine."""
    LANGS[code.strip().lower()] = pack


def _build(frags: Mapping[str, str], rules, ongoing: str, veto: str, veto_after: str, **kw) -> Pack:
    def fill(p: str) -> str:
        while True:
            q = re.sub(r"<([A-Z0-9]+)>", lambda m: "(?:" + frags[m.group(1)] + ")", p)
            if q == p:
                return q
            p = q
    return Pack(tuple((n, re.compile(fill(p)), ctx) for n, p, ctx in rules),
                re.compile(fill(ongoing)), re.compile(fill(veto)), re.compile(fill(veto_after)), **kw)


def find_promise(reply, lang: str = "", detect: Callable[[str], str] | None = None) -> Promise:
    """Does the reply promise something that happens after this turn ends?

    The named (or detected) language is tried first and the others after it, so the yes/no
    never depends on the language code: the two call sites always agree.
    """
    text = _own(reply)
    sentences = [s for s in (" ".join(p.replace("*", "").split()) for p in _SPLIT.split(text)) if s]
    if not sentences:
        return Promise(False)
    code = _txt(lang).strip().lower().replace("_", "-").split("-")[0]
    if not code and detect is not None:
        try:
            code = _txt(detect(_txt(reply))).strip().lower().replace("_", "-").split("-")[0]
        except Exception:  # a failing detector only costs the ordering
            code = ""
    order = [code] * (code in LANGS) + [c for c in LANGS if c != code]
    words = _WORD.findall(text)
    marked = bool(words) and sum(not w.isascii() for w in words) >= TONED_RATIO * len(words)
    for c in order:
        pack, prev = LANGS[c], ""
        for raw in sentences:
            body = pack.prepare(raw, marked).rstrip(" .!…")
            if body.endswith(("?", ":")) or pack.veto.search(body):  # a question or a lead-in
                prev = body
                continue
            for name, rx, needs_ctx in pack.rules:
                for m in rx.finditer(body):
                    if "no" in rx.groupindex and m.group("no") is not None:
                        continue
                    if pack.veto_after.search(body, m.start()):
                        continue
                    if needs_ctx and not (pack.ongoing.search(body, 0, m.start())
                                          or pack.ongoing.search(prev)):
                        continue
                    return Promise(True, f"{c}.{name}")
            prev = body
    return Promise(False)


# ---------------------------------------------------------------- Vietnamese

# Words whose unaccented spelling collides with a keyword. In a reply typed with accents the
# intended form keeps the plain spelling ("chờ" joins "đợi" as doi) and every other accent
# gets a trailing 0 ("nhận" -> nhan0), so "nhan" in a rule can only mean "nhắn".
_CANON = {}
for _tok in ("chờ=doi cho đợi báo nhắn gọi gởi=gui nói đưa trả chuyển đang tôi tui tớ sau mai lại ngay "
             "đã thử để bạn chị có anh chú sẽ còn vẫn rõ mình lát tí").split():
    _w, _, _to = _tok.partition("=")
    _CANON[_w] = _to or _fold(_w)
_KEYS = {_fold(w) for w in _CANON}


def _vi_prepare(toned: str, marked: bool) -> str:
    if not marked:
        return _fold(toned)

    def canon(m):
        w = m.group(0)
        f = _fold(w)
        return _CANON.get(w, f + "0") if f in _KEYS else f
    return _fold(_WORD.sub(canon, toned))


_VI = {
    "S": r"(?:em|minh|toi|tui|to)\b",                                   # the assistant
    "L": r"(?:anh chi|anh|chi|ban|chu|sep|bac|moi nguoi|ca nha|quy khach)\b",  # the owner
    "NUM": r"(?:\d+|(?:mot|hai|ba|bon|nam|sau0?|bay|tam|chin|muoi|vai|dam|it|may|chuc|nua)"
           r"(?: (?:muoi|lam|ba|nam|ruoi|chuc))?)",
    "ADV": r"(?:chu0? dong|lap tuc|nhat dinh|chac chan|co0? gang|xin phep|xin|cung|lien|ngay|moi|lai|"
           r"quay lai|tiep tuc|con|phai|luon) ",
    # Verbs that carry news back to the owner.
    "V": r"(?:bao cao|bao tin|bao(?! (?:gio|nhieu|gom|lau|gia|hanh|ve|hieu|dong)\b)|nhan tin|nhan|"
         r"thong bao|update|rep|reply|feedback|co (?:cau tra loi|phan hoi|ket qua|bao cao|so lieu) (?:cho|gui) <L>|phan hoi|hoi am|tra loi|goi(?! la\b)|ping|inbox|lien he|lien lac|gui|"
         r"len tieng|noi (?:lai|cho|voi)|thong tin (?:lai|cho|den|toi0?)|cho <L> (?:biet|hay)|cho biet|"
         r"quay lai|cap nhat(?= (?:lai|sau|cho|them|tinh hinh|tien do|ket qua|ngay|som|nhe|nha|<L>)|[,;]|$))\b",
    # Verbs that hand a product over.
    "D": r"(?:chuyen(?! (?:gi|nay|do)\b)|giao|dua|nop|ban0? giao|day (?:len|ve|qua|sang)|dang0? (?:len|bai)|"
         r"up len|tai len|share|chia se0?|post|tra (?:ket qua|lai|file|bai)|dinh kem)\b",
    "FINAL": r"<V>|<D>",
    "SUM": r"(?:tong hop|tom tat|gom|chot)\b",
    "DONE": r"(?:xong(?: xuoi| het| viec| [a-z]+ (?:nay|do))?|hoan tat|hoan thanh|co ket qua|ra ket qua|co so lieu|"
            r"co tin(?: gi)?(?: moi)?|co thong tin|co cap nhat|co phan hoi|ro roi|ro hon|nam ro|biet ro|"
            r"ve du|du ket qua|du so lieu|tim ra)\b",
    "LINK": r"(?: (?:thi|la|roi|cai|phat|ngay|lien))*",
    "PRELUDE": r"(?:da0?,?|vang,?|ok,?|khi nao|bao0? gio|luc nao|khi|he|cu|ngay khi|chung nao|den khi)",
    # After the verb: not "tell ME" (a request to the owner), not "report that ..." (said now),
    # not "... already".
    "END": r"(?!(?: lai)?(?: cho| voi| den| toi0?)? <S>)(?!(?: lai)?(?: cho)?(?: <L>)? (?:la|rang)\b)"
           r"(?![^,.;]{0,40}\broi(?: (?:a|nhe|nha|do|day|<L>))?(?:$|[,;]))",
    # Steps between "done" and the hand-over: no negation, no past, no other actor.
    # ("da" after a verb means "first", so only "da" before a verb marks the past.)
    "BAD": r"\b(?:khong|chua|chang|ko|vua|he thong|ho|no|ben (?!em|minh|toi)|da(?! roi| nhe| nha| a\b|,|$)|"
           r"tu (?:dong|day|gui|bao|ve|hien|chay|len))\b|\b<L> (?:(?:se|cu|co the|hay|nho|tu) )?<FINAL>",
    "G": r"(?:(?!<BAD>)[^,.;]){1,70}?",
    "GC": r"(?:(?!<BAD>)[^.;]){1,70}?",
    "GN": r"(?:(?!\b(?:khong|chua|chang|ko)\b)[^,.;]){1,70}?",
    # Look-alikes right before "done": already finished, or the owner is the one finishing.
    "NO": r"(?P<no>\b(?:da|vua|moi vua) (?!<S>)(?:[a-z0-9]+ ){0,3}?|(?:^|[,;] |\b(?:khi nao|bao0? gio|"
          r"luc nao|khi|neu|sau khi|doi|cho|he|de) )<L> (?:(?!<S>)[a-z0-9]+ ){0,4}?)?",
    "SOON": r"(?:lat(?: nua)?|ti(?: nua)?|ty nua|chut(?: nua)?|xiu(?: nua)?|mot (?:lat|chut|xiu)(?: nua)?|"
            r"(?:sang |chieu |toi0? |trua |ngay0? )?mai|toi0? nay|(?:sang|trua|chieu|dem)(?: nay)?|cuoi ngay0?|"
            r"cuoi buoi|<NUM> (?:phut|tieng|gio) nua)",
    "ONG": r"(?:\b<S> (?:(?:van|con|hien|cung|moi) )*(?:dang|con)\b|"
           r"(?:^|[,;] )(?:(?:da0?|vang),? )?(?:(?:van|con|hien) )*dang\b)",
}
_VI_RULES = (
    # H6/H16: "em sẽ báo lại", "sẽ nhắn ngay" (cut), not "từ giờ ... trước khi" (N2).
    ("se_bao", r"(?:\b<S> (?:(?:cung|nhat dinh|chac chan|xin phep|van|hua|xin hua|cam ket) )?|"
               r"(?:^|[,;] )(?:(?:da0?|vang|ok|oke|duoc|roi),? )?)se <ADV>{0,3}<V><END>"
               r"(?![^,.;]{0,40}\btruoc khi\b)", False),
    ("bao_lai", r"\b<S> (?:xin phep |xin )?<V> lai(?: cho)?(?: <L>)?"
                r"(?: (?:sau|ngay|lien|som|nhe|nha|a|nghe|nhen|hen|luon))*(?=$|[,;!])", False),
    ("bao_sau", r"\b<S> (?:xin phep |xin )?<ADV>{0,2}<FINAL>(?: lai)?(?: cho)?(?: <L>)?(?: [a-z0-9]+){0,4}? "
                r"(?:sau(?! day| do| nay)|lat nua|ti nua|ty nua|chut nua|xiu nua|"
                r"trong (?:it|vai|\d+) phut(?: nua)?|som nhat|khi (?:xong|co|ro)|ngay khi)\b", False),
    ("lat_bao", r"\b<SOON>,? <S> (?:se )?(?:<G> )?<FINAL><END>", False),
    # H12/H15: "xong em lọc trùng rồi gửi", "có kết quả em báo ngay".
    ("xong_em_giao", r"<NO><DONE><LINK>(?: <S>(?: se)?|, <S> se) (?:<G> )?<FINAL><END>", False),
    ("em_xong_bao", r"\b<S> (?:(?!(?:<S>|<L>|da|vua)\b)[a-z0-9]+ ){1,4}?<DONE>"
                    r"(?:(?: thi| la| roi| cai)+ (?:se )?<ADV>{0,2}<V>| se (?:<G> )?<FINAL>|"
                    r" (?!bao cao|thong bao|cap nhat)<V>(?: lai)?(?: cho)? (?:<L>|ngay|lien|nhe|nha|luon|sau)\b)"
                    r"<END>", False),
    ("xong_bao_cut", r"(?P<no>(?:^|[,;] )<L> (?!doi|cho|yen tam|oi\b|a\b)[^,.;]{1,40})?(?:^|[,;] )(?:<PRELUDE> )*(?:(?!<L>|<S>)(?:kiem tra0?|xu ly|ra soat|tong hop|[a-z]+) )?"
                     r"<DONE>(?:(?: thi| la| roi| cai)+,? (?:se )?<ADV>{0,2}<V>|,? se <ADV>{0,2}<V>|"
                     r" (?!bao cao|thong bao|cap nhat)<V>(?: lai)?(?: cho)?"
                     r"(?: (?:<L>|ngay|lien|nhe|nha|luon|sau))*(?=$|[,;!]))<END>", False),
    ("dang_xong_giao", r"(?:(?:^|[,;] )(?:<PRELUDE> )*<DONE><LINK>,? (?:<S> )?|<NO><DONE><LINK>, <S> )"
                       r"(?:se )?(?:<GC> )?<FINAL><END>", True),
    # With something still running, "when it is done I ..." is owed whatever the next step is.
    ("dang_xong_lam", r"<NO><DONE><LINK>,? <S> (?:se )?(?!khong|chua|da\b|thay|nghi|biet)[a-z]"
                      r"(?![^,.;]{0,40}\broi(?: (?:a|nhe|nha))?(?:$|[,;]))", True),
    ("co_gi_bao", r"(?:^|[,;] )(?:(?:neu|khi|he|khi nao) )?(?:co (?:[a-z0-9]+ ){1,3}?|(?:ro|thay|biet|duoc|on|ok|co) )"
                  r"(?:(?:thi|la) )?<S> (?:se )?<ADV>{0,2}<V><END>", False),
    # H16: "chờ xíu nha", "anh đợi em", "cho em vài phút".
    ("doi_chut", r"(?P<no>\b(?:khong|khoi|dung|chang|ko|chua|khach|ho|shop|nguoi ta|nhan vien|ben (?!em|minh|toi)[a-z]+)\b"
                 r"(?: [a-z0-9]+){0,3}? )?(?:"
                 r"\bdoi (?!<L>)(?:(?:<S>|<NUM>|them|khoang|chung|tam|do|trong|giup|ho|xin|nhe|a) ){0,3}?"
                 r"(?:chut|xiu|ti|ty|lat|teo|phut|giay|xi)\b|\bdoi <S>|"
                 r"\b<S> (?:xin|can)(?: them| khoang| chung)* <NUM> (?:phut|giay|tieng)\b|"
                 r"\b(?:vui long|xin|lam on|chiu kho|rang|cu) (?:doi|cho)\b(?! (?:<S>|<L>|biet|hoi|phep|xin|y kien))|"
                 r"\bcho(?: <S>| <L>)?(?: them| xin)? (?:(?:mot|1|vai|it|may) )?"
                 r"(?:chut|xiu|ti|ty|lat|teo|giay lat|phut)\b(?! (?:thong tin|y kien|goi y|vi du))|"
                 r"\bcho <S> (?:xin |them )?<NUM> (?:phut|giay)\b|"
                 r"\b(?:mot|1) (?:lat|chut|xiu|ti) (?:thoi|nhe|nha|a)\b)", False),
    # H16: doing something, then telling.
    ("lam_roi_bao", r"\b<S> (?:(?:van |con |hien )?(?:se|dang) <G>,? (?:roi|va|sau do|xong) (?:<S> )?<ADV>{0,2}<FINAL>|"
                    r"<GN>,? (?:roi|va|xong|sau do|nen) se <ADV>{0,2}<FINAL>|"
                    r"<G>,? (?:roi|va|sau do|xong) (?:<S> )?<ADV>{0,2}<V>(?: lai| cho| <L>| [a-z]+){0,4}? "
                    r"(?:sau|ngay|lien|nhe|nha|nhen|som|lai)\b)<END>", False),
    ("de_thu", r"\b(?:de <S>|<S> (?:se )?(?:[a-z]+ )?thu (?:[a-z]+ )?truoc|<S> (?:se )?(?:lam|chay|kiem|test) thu)\b"
               r"[^.;]{0,60}?(?:\b(?:roi|xong|sau do|va) (?:<S> )?(?:se )?|, (?:roi )?(?:<S> (?:se )?|se ))"
               r"<ADV>{0,2}<V><END>", False),
    # H13: still at it, with an estimate. Needs the assistant as the one working (N3).
    ("sap_xong", r"<ONG>[^.;]{0,70}?(?:\b(?:<NUM> (?:phut|tieng|gio|giay)|lat|ti|ty|chut|xiu|mot lat|mot chut|"
                 r"chut xiu|giay lat)(?: dong ho)? (?:nua|thoi|la|se|co|xong|ra)\b|\b(?:sap|gan|sap sua) (?:xong|co|ra|hoan)|"
                 r"\b(?:chac|khoang|tam|do|mat|can|them)(?: [a-z]+)? (?:<NUM> (?:phut|tieng|gio|giay)|nua tieng|nua gio))",
     False),
    # H14: waits for someone else, then the assistant itself gathers or reports.
    ("doi_roi_gom", r"(?:(?:\b<S> (?:(?:se|dang|con|van|xin|phai|can|cu) ){0,2}(?:doi|cho)|(?:^|[,;] )doi)"
                    r"(?! (?:<L>|<S>))[^.;]{2,70}?(?:\b(?:roi|xong|la|thi|se|het|du|ve)\b|,) (?:<S> )?|"
                    # Unaccented "cho" at the head of a clause may be "give": then the assistant must be named.
                    r"(?:^|[,;] )cho(?! (?:<L>|<S>))[^.;]{2,70}?\b(?:roi|xong|het|du|ve)\b,? <S> )"
                    r"(?:se )?(?:<G> )?(?:<FINAL>|<SUM>)<END>", False),
)
register_language("vi", _build(
    _VI, _VI_RULES,
    ongoing=r"\b(?:dang|van con|chua xong|con do|chay nen)\b|\bcon [a-z]+ do\b",
    # Habits (N2), back-references, offers that wait for the owner, unmarked questions (N1).
    veto=r"\b(?:tu gio|tu nay|tu day|tu bay gio|lan sau|lan toi|moi khi|moi lan|sau nay|ve sau|luc nay|hoi nay|"
         r"ban nay|khi nay|truoc do|vua roi)\b|\b(?:co muon|co can|muon|can) <S> [^,.;]{0,30}\bkhong$|"
         r"\b(?:neu|khi nao|bao0? gio|luc nao|khi|he) <L> (?:co )?(?:can|muon|thich|dong y|ok|duyet|chot|ranh|"
         r"san sang|bao0|xac nhan|cho phep|yeu cau)\b|\b<L> (?:co )?(?:can|muon)(?: [a-z0-9]+){0,3} (?:thi|la) ",
    veto_after=r"\b(?:ngay day|o day|ben duoi|duoi day|sau day|nhu sau|o tren|phia tren|ben tren|o duoi|phia duoi|kem theo|dinh kem)\b",
    prepare=_vi_prepare))


# ---------------------------------------------------------------- English

_EN = {
    "I": r"(?:i'll|i will|i'm going to|i am going to|i'm gonna|i shall|we'll|we will)",
    "NUM": r"(?:\d+|a|an|one|two|three|four|five|six|ten|fifteen|twenty|thirty|forty|a few|few|"
           r"a couple(?: of)?|couple(?: of)?|several|half an?|some)",
    "ADV": r"(?:then|also|just|definitely|be sure to|make sure to|go ahead and|immediately|promptly|quickly|"
           r"gladly|personally|certainly|still|soon|shortly|try to|aim to|need to|have to) ",
    "TELL": r"(?:let you know|get back(?: to you)?|report back|follow up|circle back|check back(?: in)?|"
            r"come back (?:to you|with)|be (?:right )?back|return with|update you|ping you|notify you|"
            r"message you|email you|text you|call you|reach out|touch base|"
            r"update (?:shortly|soon|here|this thread|when|once)|"
            r"keep you (?:posted|updated|informed|in the loop)|"
            r"give you (?:an?|the|my) (?:update|heads up|shout|summary|report|results?|answer)|"
            r"send (?:you|it|them|that|this|over|along|across|the|everything|an?)|"
            r"share (?:it|them|that|the (?:link|files?|results?|report|output|summary|findings)|my findings|"
            r"what i find|everything)|post (?:it|the results?|an update|back)|"
            r"have (?:it|them|that|this|an answer|an update|the \w+|everything|something) "
            r"(?:ready|for you|to you|done|over to you)|write back|"
            r"(?:confirm|respond|reply) (?:once|when|as soon|shortly|back|with))\b",
    "FINAL": r"(?:send|share|post|upload|deliver|email|forward|attach|publish|hand|pass|drop|report|"
             r"let you know|update you|get back|ping|notify|message|follow up|circle back|return|bring|"
             r"give you|show you|push)\b",
    "SUM": r"(?:summari[sz]e|compile|consolidate|combine|merge|collate|wrap (?:it|things|everything) up|"
           r"roll (?:it|them|everything) up|pull (?:it|them|everything) together|"
           r"put (?:it|them|everything) together|write (?:(?:it|this|that|things|everything) )?up|prepare (?:a|the))\b",
    "G": r"(?:(?!\b(?:not|never|cannot|unable)\b|n't)[^.;]){1,70}?",
    "WHEN": r"(?:once|when|as soon as|after|the moment|until)"
            r"(?! (?:you|your|a|an|any|some|customers?|clients?|people|someone|somebody|orders?|there)\b)",
    "COMP": r"\b(?:finish(?:es|ed)?|complete[sd]?|(?:is|are|'s|'re) (?:done|ready|finished|complete|through|in|back)|"
            r"wraps? up|ends|lands?|comes? (?:back|in|through)|returns?|responds?|reports? (?:in|back))\b",
    "ETA": r"(?:<NUM> (?:more )?(?:min|sec|hour|moment)|a (?:bit|moment|sec|while|little while)|shortly|soon|"
           r"any (?:minute|second|moment)|momentarily)",
    "CUE": r"\b(?:done|ready|finish\w*|complete\w*|wrap\w*|have (?:it|them|the|an|results)|take|need|"
           r"give (?:me|it)|left|to go|away|be back|results?)\b",
}
_EN_RULES = (
    ("ill_tell", r"\b<I> <ADV>{0,3}<TELL>(?![^,.;]{0,50}\bbefore\b)", False),
    ("will_tell_cut", r"(?:^|[,;] )will <ADV>{0,3}<TELL>", False),
    ("youll_hear", r"\byou(?:'ll| will| should| can expect to|'re going to) (?:hear (?:back )?from me|"
                   r"hear back(?! from)|(?:get|have|receive|see) (?:[^,.;]{0,40}?from me|(?:(?!\bfrom\b)[^,.;]){0,40}?"
                   r"\b(?:(?:in|within) <NUM> (?:more )?(?:min|sec|hour)|shortly|soon|tonight|tomorrow|later today)))|"
                   r"\bexpect (?:an?|my|the) (?:update|message|reply|answer|report|summary) "
                   r"(?:from me|shortly|soon|in|by|within)\b", False),
    ("hold_on", r"(?P<no>\b(?:no need to|don't|do not|needn't|not have to|without|never) (?:\w+ ){0,2})?"
                r"\b(?:hold on|hang on|hang tight|sit tight|bear with me|one (?:moment|sec|second|minute)|"
                r"just a (?:moment|sec|second|minute|bit|min)|give me (?:a|another|one|two|\d+|a few|"
                r"a couple(?: of)?|some|just a) ?(?:more )?(?:moment|sec|second|minute|min|bit|while|time)s?|"
                r"be right back|brb|back (?:shortly|soon|in a)|please (?:wait|stand by|hold)|stand by|stay tuned|"
                r"wait a (?:moment|sec|second|minute|bit)|a moment,? please|won't be long|"
                r"(?:this|it)(?:'ll| will| may| might| could| should) take (?:me )?(?:<NUM>|just|about|around|a little|some))\b", False),
    ("do_then_tell", r"\b(?:let me|<I>|i'm|i am) <G>(?: and then| and| then|,) (?:i'll |i will |will )?<ADV>{0,3}<TELL>", False),
    # H12/H15: something finishes, then the assistant does the rest and hands over.
    ("when_done", r"\b<WHEN>[^.;]{0,60}?\b<I>(?: then)? (?:<G> )?(?:<FINAL>|<SUM>)|"
                  r"\b<I>(?: then)? (?:<G> )?(?:<FINAL>|<SUM>)[^.;]{0,50}?\b<WHEN>", False),
    # A named thing completes: whatever the assistant says it will do next is owed.
    ("when_it_completes", r"\b<WHEN> [^.;,]{0,40}?<COMP>[^.;]{0,20}?\b<I>\b|\b<I>\b[^.;]{0,70}?\b<WHEN> [^.;,]{0,40}?<COMP>", False),
    ("running_then", r"\b<I>(?: then)? (?:<G> )?(?:send|share|post|upload|deliver|email|forward|attach|publish|"
                     r"hand|pass|drop|report back|let you know|update you|get back|ping|notify|message|push)\b",
     True),
    # H13 (N4): the assistant is still at it and gives an estimate.
    ("still_eta", r"(?:\bi(?:'m| am)(?: (?:still|currently|just|now|almost|nearly|done|busy|halfway through))* (?!going to\b)\w+ing\b|"
                  r"(?:^|[,;] )(?:still|currently|almost|nearly) \w+ing\b)[^.;]{0,90}?"
                  r"(?:<CUE>[^.;]{0,30}?\b<ETA>|\b<ETA>[^.;]{0,30}?<CUE>|\b(?:almost|nearly|just about) "
                  r"(?:done|there|finished|ready|through))", False),
    # H14: waiting on others, then the assistant reports.
    ("wait_then", r"(?P<no>\b(?:wait\w*|hold\w*) (?:for|on|until) (?:you|your)\b)|"
                  r"\b(?:wait|waiting|holding|hold off|holding off|standing by|pausing)\b[^.;]{0,90}?"
                  r"\b(?:<I>|i)(?: then)? (?:<G> )?(?:<FINAL>|<SUM>)|"
                  r"\b<I> (?:wait|hold)\b[^.;]{0,60}?(?:\band|\bthen|,) (?:then )?(?:<G> )?(?:<FINAL>|<SUM>)", False),
)
register_language("en", _build(
    _EN, _EN_RULES,
    ongoing=r"\b(?:still|currently|in progress|underway|in the background|not (?:done|finished|ready|complete)|"
            r"hasn't finished)\b|(?:\bis|\bare|'s|'re|\bi'm|\bam) (?:now |being |already |just )?(?!going to\b)\w{3,}ing\b",
    veto=r"\b(?:from now on|next time|going forward|in (?:the )?future|every time|whenever|each time|as a rule|"
         r"always|feel free|let me know|should i)\b|\b(?:once|when|after|as soon as|until) you\b|"
         r"\bjust (?:say|tell me|ask)\b|\bif you(?:'d| would)? (?:like|want|need|prefer|wish)\b|"
         r"\b(?:would|do|did) you (?:like|want|need)\b",
    veto_after=r"\b(?:below|here's|here is|here are|as follows|attached|following|right now)\b"))


# ---------------------------------------------------------------- the honest line

_LINE = {
    "vi": ("Câu trả lời trên hẹn sẽ báo lại nhưng KHÔNG đặt việc nền nào, nên sẽ không có báo cáo nào "
           "tự về đây. Nhắn \"làm luôn\" để làm ngay, hoặc \"giao việc nền\" để đẩy vào hàng đợi và "
           "kết quả tự rơi về khung chat này.",
           "\n\nLưu ý thêm: việc nền của brain này chưa tự chạy, có giao thì cũng nằm chờ. "
           "{where} nếu muốn nó chạy một mình.",
           "Bật \"AI tự vận hành\" ở trang Việc cần làm"),
    "en": ("I said I would report back but queued NO background work, so no report will arrive here "
           "on its own. Reply \"do it now\" and I will do it right away, or \"queue it\" and I will "
           "queue it so the result lands in this chat by itself.",
           "\n\nAlso note: background work in this brain does not run on its own yet, so queued work "
           "just waits. {where} to let it run by itself.",
           "Turn on \"AI self-driving\" on the Tasks page"),
}


def honest_line(orchestration="", pick=None, where_on: str = "") -> str:
    """H11. `pick(vi, en)` returns the text in the interface language; `where_on` names the
    place to switch the board on, already in that language."""
    def one(lang):
        base, extra, default = _LINE[lang]
        if _txt(orchestration).strip() == "auto":
            return base
        return base + extra.format(where=" ".join(_txt(where_on).split()) or default)
    return _choose(pick, one("vi"), one("en"))


def after_turn(reply, lang: str = "", *, detect=None, pick=None, where_on: str = "", **data) -> dict:
    """Call site A: run after every turn. `data` is what background() takes.
    `line` is empty unless there is a promise with nothing behind it."""
    promise = find_promise(reply, lang, detect)
    backed = has_backing(**data)
    line = honest_line(data.get("orchestration", ""), pick, where_on) if promise and not backed else ""
    return {"promise": promise.found, "pattern": promise.pattern, "backed": backed, "line": line}
