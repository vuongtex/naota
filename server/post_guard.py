"""Duplicate post guard: one post reaches one channel once, however many jobs try."""
import contextlib
import hashlib
import json
import logging
import os
import re
import threading
import time
import unicodedata

log = logging.getLogger("chong-dang-trung")

BLOCK = 24 * 3600    # imposed: a live post blocks its twin for 24 hours
HOLD = 15 * 60       # imposed: an abandoned reservation frees itself after 15 minutes
KEEP = BLOCK + HOLD  # after this no rule can read an entry any more (see quyet-dinh.md)
MIN_LEN = 20         # imposed: shorter text is not a post
PREVIEW = 80         # imposed: recognisable start of a post, also the legacy match key
DENY_MAX = 2000      # imposed: the server cuts longer reasons
MADE_MAX = 4000      # characters of result ids worth remembering per post (see quyet-dinh.md)
TRIES = 1000         # objects read one by one in a long text; after that only signs are read
FORMAT = 2
FILE = "da-dang.json"

# Channels where every "create" is a post; any other channel needs a NOUNS word in the action name.
CHANNELS = {"facebook", "instagram", "threads", "tiktok", "youtube", "linkedin", "twitter", "x", "mastodon"}
NATIVE_TOOLS = dict.fromkeys(("fb_page_post", "fb_page_photo", "fb_page_album", "fb_page_video"), "facebook")
TWO_STEP = {"instagram", "threads"}  # a container may be created first, published second
MAKE = {"CREATE", "CREATION", "POST", "PUBLISH", "UPLOAD", "SHARE", "SCHEDULE", "SUBMIT"}
NOUNS = {"POST", "POSTS", "PIN", "PINS", "TWEET", "STORY", "REEL", "BLOG", "BLOGPOST", "ARTICLE", "NEWS"}
SKIP = {"COMMENT", "COMMENTS", "REPLY", "REPLIES", "MESSAGE", "MESSAGES", "DM", "EMAIL", "EMAILS", "MAIL", "DELETE",
        "REMOVE", "UPDATE", "EDIT", "GET", "LIST", "SEARCH", "FETCH", "READ", "INSIGHTS", "ANALYTICS", "LIKE",
        "REACTION", "COVER", "PICTURE", "PLAYLIST", "THUMBNAIL", "DRAFT", "DRAFTS", "AD", "ADS", "ADSET", "CREATIVE",
        "CREATIVES", "CAMPAIGN", "TEMPLATE", "TEMPLATES", "CALENDAR", "DOC", "DOCS", "SHEETS", "DRIVE", "NOTE",
        "LIBRARY", "STORAGE", "ASSET", "CHUNK", "CATEGORY", "TAG", "EVENT", "EVENTS"}
PRIVATE = {"notion", "confluence", "coda", "slack", "discord", "microsoft", "asana", "clickup", "jira", "linear",
           "shortcut", "zendesk", "intercom", "freshdesk", "googleads", "metaads"}  # nobody outside reads these
# Main text first: the first field long enough is the post, the others only accompany it (H3).
TEXT_FIELDS = ("message", "caption", "commentary", "text", "post_text", "content", "body", "summary", "description")
TITLE_FIELDS = ("title", "post_title", "headline")
ACCOUNT_FIELDS = ("page_id", "page", "ig_user_id", "instagram_business_account_id", "account_id", "profile_id",
                  "location_id", "owner_id", "board_id", "subreddit", "site_id", "site", "blog_id", "user_id", "author")
REPLY_FIELDS = ("reply_to_id", "reply_to", "in_reply_to_tweet_id", "reply_in_reply_to_tweet_id",
                "in_reply_to_status_id", "comment_id", "parent_comment_id")
STATE_FIELDS = {"status", "poststatus", "privacystatus", "privacylevel", "visibility", "lifecyclestate"}
NOT_PUBLIC = {"draft", "private", "pending", "self_only"}
LATER = re.compile("schedul|publish(at|time|date)")
CONTAINER_FIELDS = ("creation_id", "container_id")
ASIDE = {"session", "user", "page", "from", "author", "account", "owner", "request"}  # their ids are not the post
NAME_KEYS, PARAM_KEYS = ("tool_slug", "slug", "action"), ("arguments", "params", "input")
ID_KEYS = ("id", "post_id", *CONTAINER_FIELDS)
SIGN = re.compile(r'"(?P<key>%s)"\s*:\s*' % "|".join(["successful", "success", "isError", "error", *ID_KEYS, *ASIDE]))
# In a long text: a page script or style, a run of page tags (both skipped), a sign, or the start of an object.
SPOT = re.compile(r"<(?P<tag>script|style)\b.*?(?:</(?P=tag)|\Z)|(?:<(?!script|style)[a-z/!][^<>]*>[^<{\"]*)+|"
                  + SIGN.pattern + r'|\{(?=\s*")', re.I | re.S)
BEGUN = re.compile(r'\{(?=\s*")|"(?=[^"])|[1-9tf]|')  # how a value begins that cannot be read to its end
PEEK = {"": None, "t": True, "f": False, "{": {"cut": True}}  # any other beginning is a text or a number
# Digits beyond a 64-bit id stay text: turning a very long number into an int is slow or refused.
DECODER = json.JSONDecoder(strict=False, parse_int=lambda digits: int(digits) if len(digits) <= 20 else digits)
SCAN = DECODER.scan_once
HASHTAG = re.compile(r"#\S+")

_HEAD = "BLOCKED BY THE DUPLICATE POST GUARD. This is a safeguard doing its job, not an error to fix or work around.\n"
_LIVE = ("{what} would publish a post that is already live or scheduled on {where}. It went out at {when} (server "
         "local time, year-month-day). It begins: \"{preview}\"\nDo not retry, do not switch tools, and do not reword "
         "it, edit a few words or change hashtags to get it through: customers would see the same post twice.\n"
         "Tell the owner, in the owner's language, that this post has been on {channel} since {when}, so nothing was "
         "posted now. If the owner keeps a content sheet, calendar or tracking table, mark this post as posted there."
         "\nPublishing it again is the owner's decision, not yours; the guard stops blocking this post 24 hours after "
         "it went out. The same post on another channel or page is not affected.")
_BUSY = ("{what} would publish a post that another job (a schedule or another chat) is publishing on {where} right "
         "now. That job started at {when} (server local time, year-month-day) and has not reported its result yet. "
         "It begins: \"{preview}\"\nDo not post it, do not retry now, do not switch tools, and do not reword it.\n"
         "Wait for the other job's result (look at the page or at the owner's tracking table), then tell the owner, "
         "in the owner's language, what happened to this post on {channel}. If it went live, make sure the records "
         "say posted. If it failed, say so; sending it again is the owner's decision, not yours.")
_SAME = ("{what} repeats a post for {where} that is already in this same call. It begins: \"{preview}\"\n"
         "Do not reword the copy to get it through: customers would see the same post twice. Keep it "
         "once and tell the owner, in the owner's language, that the list for {channel} had it twice ({when}, server "
         "local time). Posting it twice is the owner's decision, not yours.")
_BATCH = "\nNothing in this call was run and no other item was reserved. Resend the other items without this post."


def _fold(text):  # same text whatever the case, spacing, line breaks or accent encoding
    return " ".join(unicodedata.normalize("NFC", text).lower().split())


def _normalize(text):
    return _fold(HASHTAG.sub(" ", _fold(text)))


def _scalar(value):  # ids arrive as text or numbers; anything else is not an id
    return str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""


def _items(tool, args):
    """Split a call into (action, params) pairs; None keeps the place of an unusable batch item."""
    raw = next((args[k] for k in ("tools", "actions") if isinstance(args.get(k), list)), None)
    if raw is None:
        raw = [args]
        if "tool_slug" not in args or "arguments" not in args:
            return [(tool, args)]
    out = []
    for item in raw:
        item = item if isinstance(item, dict) else {}
        name = next((item[k] for k in NAME_KEYS if isinstance(item.get(k), str)), None)
        params = next((item[k] for k in PARAM_KEYS if isinstance(item.get(k), dict)), None)
        if name and name.rsplit("__", 1)[-1] not in NATIVE_TOOLS:
            name = name.upper()  # batch tools accept action names in any case
        out.append((name, params) if name and params is not None else None)
    return out


def _channel(name):
    """Channel an action publishes to, or "" unless its name clearly says it makes a public post (H1, H2)."""
    head, *rest = name.split("_")
    head, words = head.lower(), set(rest)
    if not name.isupper() or not rest or SKIP & words or head in PRIVATE:
        return ""
    nouns = NOUNS & words
    if head in CHANNELS:  # an upload without a video only fills the media store
        return head if MAKE & words and (nouns or "UPLOAD" not in words or "VIDEO" in words) else ""
    # POST is a verb and a noun: alone it proves nothing (HTTP-style names such as ACME_POST_TICKET)
    verb = (MAKE - {"POST", "UPLOAD"}) & words or (rest[0] == "POST" and nouns - {"POST"})
    return head if nouns and verb else ""


def _not_public(args):
    flat = {str(k).replace("_", "").lower(): str(v).lower() for k, v in args.items() if isinstance(v, (str, int))}
    if any(LATER.search(k) and v not in ("", "0", "false") for k, v in flat.items()):
        return False  # hidden now, but scheduled to go out
    return (flat.get("published") == "false" or "true" in (flat.get("draft"), flat.get("isdraft"))
            or any(flat.get(k) in NOT_PUBLIC for k in STATE_FIELDS))


def _job(name, args):
    """Describe the post one action would create; None unless it clearly is one (H1, H2)."""
    name = name.rsplit("__", 1)[-1]
    platform = NATIVE_TOOLS.get(name) or _channel(name)
    if not platform or any(args.get(k) for k in REPLY_FIELDS) or _not_public(args):
        return None  # replies are made with the post tools on some channels
    cid = next(filter(None, (_scalar(args.get(k)) for k in CONTAINER_FIELDS)), "") if platform in TWO_STEP else ""
    accounts = [_fold(_scalar(args[k])) for k in ACCOUNT_FIELDS if _scalar(args.get(k))] or [""]
    titles, bodies = ([_normalize(args[k]) for k in keys if isinstance(args.get(k), str)]
                      for keys in (TITLE_FIELDS, TEXT_FIELDS))
    # A title only tells posts apart when no body is long enough to do it (H3).
    norm = next((t for t in bodies if len(t) >= MIN_LEN), None) or _fold(" ".join(titles + bodies))
    if not cid and len(norm) < MIN_LEN:
        return None
    # Only a name that says so is a container step; when unsure the post counts as live (H13).
    box = platform in TWO_STEP and "PUBLISH" not in name and ("CONTAINER" in name or "IG_USER_MEDIA" in name)
    body, mark = (hashlib.sha256("\n".join(parts).encode()).hexdigest()
                  for parts in ((platform, norm), (platform, accounts[0], norm)))
    return {"name": name, "platform": platform, "account": accounts[0], "accounts": accounts, "norm": norm,
            "texts": [norm, *bodies, " ".join(bodies)], "body": body, "fp": mark, "cid": cid, "box": box}


def _jobs(tool, args):
    items = _items(tool, args) if isinstance(tool, str) and isinstance(args, dict) else []
    return [dict(job, idx=i, of=len(items)) for i, item in enumerate(items) if item and (job := _job(*item))]


def _owner(tool, args, turn):
    """Fingerprint of one call. Only a hint: arguments may gain or lose fields before the post hook (G1)."""
    return hashlib.sha256(json.dumps([tool, args, turn], skipkeys=True, default=repr).encode()).hexdigest()


_Signs = type("_Signs", (tuple,), {})  # (key, value) pairs found in broken JSON


def _decode(result):
    """Results come as objects or text; text may hold JSON among words, or JSON cut short (G11, G12)."""
    if not isinstance(result, str):
        return result
    text = result.strip()
    blocks, signs = [{"error": "ERROR"}] if text[:5].upper() == "ERROR" else [], []
    with contextlib.suppress(ValueError, RecursionError):
        return DECODER.decode(text) if SIGN.search(text) else blocks
    at, cut, tries = 0, 0, TRIES  # up to `cut` the text is known to belong to a broken object: only its signs matter
    while (spot := SIGN.search(text, at, cut) if at < cut else SPOT.search(text, at)) or at < cut:
        if not spot:
            at = cut
            continue
        (start, at), key = spot.span(), spot["key"]
        if text[start] == "<" or key and not cut:
            continue  # page tags and scripts, or words outside any object
        begin = at if key else start
        value = PEEK.get(BEGUN.match(text, begin)[0], "cut")
        try:
            if tries > 0:
                value, at = SCAN(text, begin)
            if not key:
                blocks.append(value)
                tries -= 1
        except (ValueError, StopIteration, RecursionError) as exc:
            tries -= 1
            stop = getattr(exc, "pos", getattr(exc, "value", len(text)))  # no position: nested too deep to read
            cut = max(cut, begin + 1, stop)
            at = max(at, stop) if key else start + 1  # what a broken value holds is not a sign
        if key:
            signs.append((key, value))
        cut = cut if tries > 0 else len(text)
    return [*blocks, _Signs(signs)] if signs else blocks


def _walk(tree):
    """Every object and list that can speak about the post, outermost first, however deep or circular."""
    stack, known = [tree], set()
    while stack:
        node = stack.pop()
        if id(node) not in known and isinstance(node, (dict, list, _Signs)):
            known.add(id(node))
            yield node
            kids = node if isinstance(node, list) else () if isinstance(node, _Signs) else [
                v for k, v in node.items() if k not in ASIDE and not (k == "error" and isinstance(v, dict))]
            stack.extend([v for v in reversed(kids) if isinstance(v, (dict, list, _Signs))])


def _judge(nodes):
    """(clearly failed, ids of what was made). Anything unclear counts as posted (H7)."""
    live = fail = False
    made, size = {}, 0
    for node in nodes:
        for key, val in node.items() if isinstance(node, dict) else node if isinstance(node, _Signs) else ():
            if key in ("successful", "success") and isinstance(val, bool):
                live, fail = live or val, fail or not val
            elif (key == "isError" and val is True) or (key == "error" and val and isinstance(val, (dict, str))):
                fail = True
            elif key in ID_KEYS and (mark := _scalar(val)):
                live = live or key not in CONTAINER_FIELDS  # a container is not a live post
                made[mark], size = True, size + len(mark)
    return fail and not live, list(made) if size <= MADE_MAX else []


def _rows(nodes, count):
    """Per-item results of a batch: a list as long as the batch, best with a "response" in each row."""
    fits = [n for n in nodes if isinstance(n, list) and len(n) == count and all(isinstance(x, dict) for x in n)]
    return next((n for n in fits if all("response" in x for x in n)), fits[0] if fits and count > 1 else None)


def _active(entry, now):
    age = abs(now - entry["t"])  # a stamp from a clock that ran ahead must not block for ever
    return age <= BLOCK if entry["state"] == "done" else entry["state"] in ("pending", "staged") and age < HOLD


def _valid(entry):
    return (isinstance(entry, dict) and isinstance(entry.get("t"), (int, float)) and not isinstance(entry["t"], bool)
            and all(isinstance(entry.get(k), str) for k in ("state", "platform", "preview")))


def _parse(raw):
    """Read the current format or the flat dictionary written by versions 1.x."""
    new = raw.get("v") == FORMAT and isinstance(raw.get("posts"), dict)
    legacy = raw.get("old") if new else list(raw.values())
    book = {"v": FORMAT, "posts": {}, "old": []}
    for mark, entry in (raw["posts"] if new else {}).items():
        if _valid(entry) and isinstance(entry.get("account"), str):
            book["posts"][mark] = entry
    for entry in legacy if isinstance(legacy, list) else []:
        if _valid(entry) and entry["state"] in ("pending", "done"):
            start = _normalize(entry["preview"])[:PREVIEW]
            if len(start) >= MIN_LEN:  # shorter than a post: could only match by accident
                book["old"].append(dict(entry, platform=entry["platform"].lower(), preview=start))
    return book


def _message(job, hit, same_call):
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(hit["t"]))
    where = job["platform"] + (f' (page or account "{job["account"][:PREVIEW]}")' if job["account"] else "")
    what = ("Item {} of this call ({})" if job["of"] > 1 else "{1}").format(job["idx"] + 1, job["name"][:PREVIEW])
    body = (_SAME if same_call else _LIVE if hit["state"] == "done" else _BUSY).format(
        what=what, where=where, when=when, channel=job["platform"], preview=hit["preview"])
    return (_HEAD + body + (_BATCH if job["of"] > 1 else ""))[:DENY_MAX]


class Guard:
    def __init__(self, data_dir, clock=time.time):
        self._path = os.path.join(os.fspath(data_dir), FILE)
        self._clock = clock
        self._lock = threading.Lock()  # check-then-reserve must be one step (H5)
        self._book = _parse({})
        self._unsaved = False
        self._refused = {}  # body -> our own denials whose post hook is still to come

    def _load(self):
        if self._unsaved:
            return self._book  # disk is behind memory after a failed write
        try:
            with open(self._path, encoding="utf-8") as handle:
                raw = dict(json.load(handle))
        except (FileNotFoundError, ValueError, TypeError) as exc:
            raw = {}
            if not isinstance(exc, FileNotFoundError):
                log.warning("%s is damaged (%s); starting empty, bad copy kept as .corrupt", FILE, exc)
                with contextlib.suppress(OSError):
                    os.replace(self._path, self._path + ".corrupt")
        except OSError as exc:
            log.warning("cannot read %s (%s); using memory", FILE, exc)
            return self._book
        self._book = _parse(raw)
        return self._book

    def _save(self, now):
        book = self._book
        book.update(posts={k: e for k, e in book["posts"].items() if abs(now - e["t"]) <= KEEP},
                    old=[e for e in book["old"] if abs(now - e["t"]) <= KEEP])
        tmp = f"{self._path}.{os.getpid()}.tmp"
        try:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(book, handle, ensure_ascii=False)
            os.replace(tmp, self._path)  # atomic on Windows, macOS and Linux
            self._unsaved = False
        except OSError as exc:
            self._unsaved = True
            log.warning("cannot write %s (%s); remembering in memory for this run", FILE, exc)

    def _held(self, posts, job):
        """Entry whose container this job publishes. A one-step guess turns out to be a container here (H13)."""
        near = {k: e.get("cids") or () for k, e in posts.items()
                if e["platform"] == job["platform"] and (e["state"] != "done" or e.get("guess"))}
        return next((k for k, cids in near.items() if job["cid"] in cids), None) or next(
            (k for k, cids in near.items() if not cids and posts[k]["state"] == "staged"), None)

    def _slot(self, posts, job, owner, failed):
        """Slot this finished call holds, found by post text as other arguments may have changed (G1)."""
        if job["cid"] and (mark := self._held(posts, job)) and posts[mark]["state"] == "pending":
            return mark
        if failed and posts.get(job["fp"], {}).get("state") == "done":
            return None  # a late failure never undoes a live post (G10)
        same = {k: (k == job["fp"], e.get("owner") == owner, e.get("account") in job["accounts"])
                for k, e in posts.items() if e["state"] == "pending" and e.get("body") == job["body"]}
        best = max(same, key=same.get, default=None)
        if failed and best and (len(same) > 1 and not any(same[best])
                                or posts[best].get("late") and posts[best].get("owner") != owner):
            return None  # may be someone else's slot: let it run out rather than risk a double post (G9)
        return best

    def pre(self, tool_name=None, args=None, turn=None, **_):
        try:
            if jobs := _jobs(tool_name, args):
                with self._lock:
                    return self._reserve(jobs, _owner(tool_name, args, turn))
        except Exception:
            log.exception("duplicate post guard: pre hook failed, the call goes through")

    def _reserve(self, jobs, owner):
        now, book, taken = self._clock(), self._load(), {}
        for job in jobs:
            mark = self._held(book["posts"], job) if job["cid"] else job["fp"]
            if job["cid"]:  # the publish step carries no text and is never refused
                if mark:
                    taken[mark] = dict(book["posts"][mark], t=now, state="pending", owner=owner, late=False,
                                       cids=[*book["posts"][mark].get("cids", ()), job["cid"]])
                continue
            prev = book["posts"].get(mark)
            hit = taken.get(mark) or (prev if prev and _active(prev, now) else None)
            hit = hit or next((e for e in book["old"] if e["platform"] == job["platform"]
                               and any(t.startswith(e["preview"]) for t in job["texts"]) and _active(e, now)), None)
            if hit:
                self._refused[jobs[0]["body"]] = self._refused.get(jobs[0]["body"], 0) + 1
                return {"deny": _message(job, hit, mark in taken)}
            taken[mark] = {"t": now, "state": "pending", "platform": job["platform"], "owner": owner,
                           "account": job["account"], "body": job["body"], "preview": job["norm"][:PREVIEW],
                           "late": bool(prev and prev["state"] == "pending")}  # the old holder may still report
        if taken:
            book["posts"].update(taken)
            self._save(now)

    def post(self, tool_name=None, args=None, result=None, denied=False, turn=None, **_):
        try:
            if jobs := _jobs(tool_name, args):
                first = jobs[0]["body"]
                with self._lock:
                    if denied and self._refused.get(first):  # we refused it: the slot is someone else's
                        self._refused[first] -= 1
                    else:
                        self._settle(jobs, _owner(tool_name, args, turn), None if denied else _decode(result), denied)
        except Exception:
            log.exception("duplicate post guard: post hook failed")

    def _settle(self, jobs, owner, tree, denied):
        now, posts, nodes = self._clock(), self._load()["posts"], list(_walk(tree))
        rows = _rows(nodes, jobs[0]["of"])
        whole = (True, []) if denied else None if rows else _judge(nodes)
        changed = False
        for job in jobs:
            failed, made = whole or _judge(_walk(rows[job["idx"]]))
            mark = self._slot(posts, job, owner, failed)
            if not mark:
                continue  # only a slot still held is settled (G10)
            entry, changed = posts[mark], True
            entry["t"] = now
            if entry.get("cids") or job["cid"]:  # failed publish: free the slot, keep the container for a retry (H8)
                entry.update(state="open" if failed else "done", guess=False)
            elif failed:
                del posts[mark]
            elif job["box"]:
                entry.update(state="staged", cids=made)
            else:
                entry.update(state="done", cids=made, guess=job["platform"] in TWO_STEP and bool(made))
        if changed:
            self._save(now)


def register(ctx, clock=time.time):
    guard = Guard(ctx.data_dir, clock)
    ctx.register_hook("pre_tool_call", guard.pre)
    ctx.register_hook("post_tool_call", guard.post)
    return guard
