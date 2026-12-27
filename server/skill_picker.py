"""Chooses the skills that fit what the owner just said. Never raises, never calls out."""
import functools
import hashlib
import re
import sys
import threading
import time
from collections import OrderedDict, namedtuple

from brain_path import canonical_brain
from skill_match import HEAD, TAIL, Index, content, hands_over, is_plain, is_talk, says_nothing, weight_of
from skill_memory import Ledgers, teaches

SHOWN_MAX = 3               # imposed
BLOCK_MAX = 3800            # imposed
DESCRIPTION_MAX = 1024      # imposed
TURN_SECONDS = 4 * 3600     # at least 3 hours is imposed
SESSIONS_MAX = 4000         # at least 2,000 is imposed
INDEXES_MAX = 64            # at least 16 brains, with languages and replaced descriptions

# Every number below: quyet-dinh.md says where it comes from, thu_con_so.py tries the others.
SUGGEST = 0.35              # least evidence, times how much of the sentence it answers, to be named at all
BESIDE = 0.6                # share of the best score a second suggestion needs
FIND = 0.25                 # the AI asked on purpose: weaker evidence is welcome
SURE = 0.55                 # the same measure, to load ahead
SURE_RIVAL = 0.65           # the runner-up may have this share of the best score
CLOSE = 0.75                # a runner-up with this share of the best score always leaves a doubt
CORE_RIVAL = 0.65           # or, in a request, any score when the main job was meant this much less
SURE_SAID, SURE_CORE = 2, 0.35  # one shared word is never sure; nor is a skill whose main job was not named
ASKED_CORE = 0.7            # work handed over: the main word alone is enough when it names this skill's job
MANY_SAID, MANY_SURE = 4, 0.8  # or so many things of the sentence that its main job need not be named
UNCLEAR = 0.65              # a message that says less than this leans on the ones before
EARLIER = (0.8, 0.5, 0.3)   # how much the previous messages count, newest first
ALIKE = 0.5                 # share of common words that makes two sentences the same request
LEARNED = 0.8               # what a learned sentence is worth when it comes back word for word
LEARNED_SURE, LEARNED_TIMES = 0.8, 2  # nearly the same sentence, met this often: sure
NEAR_TIE = 0.05             # what the past may add to a clear message: it settles ties, no more
WORKING, WORKING_CLEAR = 0.7, 0.08  # the skill in use: carries an unclear message, settles ties of a clear one
SHOWN_OFTEN, TIRED = 10, 0.85  # named this often and taken less than once in ten: it counts a little less

Pick = namedtuple("Pick", "slug score coverage solid said core proof named learned")

OPEN = "<naota_skill_hints>"
INTRO = ("The owner keeps written instructions for some jobs; the closest to this message are below, closest first. "
         "Compare each line with what the owner really wants done. If one is made for that job, call "
         "naota_use_skill(name=\"<slug>\") before you start and work the way it says. If none is, load nothing and "
         "answer as if this list were not here.")
_BLOCK = re.compile(re.escape(OPEN + "\n" + INTRO) + r"\n((?:- [^\n]*\n){1,%d})</naota_skill_hints:([0-9a-f]{8})>\n\n" % SHOWN_MAX)


def _safely(empty):
    """The chat turn goes on without hints whatever happens here."""
    def wrap(function):
        @functools.wraps(function)
        def guarded(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except Exception as problem:
                print("naota: skill hints skipped (%s in %s)" % (type(problem).__name__, function.__name__), file=sys.stderr)
                return empty()
        return guarded
    return wrap


def _nothing():
    return {"action": "none", "slug": "", "suggested": [], "score": 0.0, "second_score": 0.0, "coverage": 0.0}


# --- The block in front of a message ------------------------------------------------------------

def _one_line(text, limit):
    # A description comes from strangers: it may not contain line breaks or anything like our own tags.
    text = " ".join(str(text or "").split()).replace("</naota", "< /naota").replace("<naota", "< naota")
    return text if len(text) <= limit else text[:limit - 6] + " [cut]"


def make_block(rows):
    """`rows`: skills, best first. The first keeps its whole description; the others share what is left."""
    if not rows:
        return ""
    heads = ["- %s | %s | %s: " % (_one_line(row["slug"], 100), _one_line(row["name"], 120), _one_line(row["group"], 60))
             for row in rows[:SHOWN_MAX]]
    room = BLOCK_MAX - len(OPEN) - len(INTRO) - 40 - sum(map(len, heads)) - len(heads)
    lines = []
    for at, (head, row) in enumerate(zip(heads, rows)):
        others = len(heads) - at - 1
        share = max(DESCRIPTION_MAX, room - 300 * others) if at == 0 else room // (others + 1)
        text = _one_line(row["description"], max(20, share))
        room -= len(text)
        lines.append(head + text + "\n")
    body = "".join(lines)
    return "%s\n%s\n%s</naota_skill_hints:%s>" % (OPEN, INTRO, body, _seal(body))


def _seal(body):
    return hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()[:8]


def strip_block(message):
    """H12. The owner's own words; anything that is not exactly our block stays."""
    if not isinstance(message, str) or not message.startswith(OPEN):
        return message
    found = _BLOCK.match(message)
    return message[found.end():] if found and _seal(found.group(1)) == found.group(2) else message


# --- The picker -----------------------------------------------------------------------------------

class _Recent:
    """A dictionary with a ceiling: what was not used for longest goes first."""

    def __init__(self, most):
        self._items, self._most, self._lock = OrderedDict(), most, threading.Lock()

    def get(self, key):
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
            return self._items.get(key)

    def put(self, key, value):
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self._most:
                self._items.popitem(last=False)


class _Turn:
    def __init__(self, text, shown, at):
        self.text, self.shown, self.at = text, set(shown), at
        self.hit, self.taught = set(), False


class SkillPicker:
    """`list_skills(brain, lang)` gives the enabled skills as {slug, name, description, group, path};
    `stamp(brain, lang)` changes when any of them does; `split_body(text)` cuts the head off a SKILL.md;
    `frozen()` gives a fixed list for a trial, or None."""

    def __init__(self, list_skills, stamp, split_body, frozen=lambda: None, clock=time.time):
        self._list, self._stamp, self._split, self._frozen, self._clock = list_skills, stamp, split_body, frozen, clock
        self._indexes, self._trials = _Recent(INDEXES_MAX), _Recent(4)
        self._turns, self._working = _Recent(SESSIONS_MAX), _Recent(SESSIONS_MAX)
        self._ledgers, self._lock = Ledgers(clock), threading.Lock()

    # --- What the app calls ---

    @_safely(str)
    def suggest(self, brain, text, before=(), session="", lang="", skip=(), descriptions=None):
        """H11. The block for this message, or "". Notes what was named, so learning can follow."""
        brain, index, picks = self._pick(brain, text, before, session, lang, skip, descriptions)
        picks = _good(picks)
        if index is None or self._frozen() is not None:
            return make_block([index.skills[pick.slug] for pick in picks]) if index else ""
        if session and isinstance(text, str) and text.strip():
            shown = [pick.slug for pick in picks]
            self._turns.put((brain, session), _Turn(text[:HEAD + TAIL], shown, self._clock()))
            if shown:
                self._ledgers.of(brain).count(shown, shown=1)
        return make_block([index.skills[pick.slug] for pick in picks])

    @_safely(_nothing)
    def decide(self, brain, text, before=(), session="", lang="", skip=(), descriptions=None):
        """H14, for loading ahead and for trials. Counts nothing."""
        return _decision(self._pick(brain, text, before, session, lang, skip, descriptions)[2], isinstance(text, str) and hands_over(text))

    @_safely(_nothing)
    def judge(self, skills, text):
        """H22. The same decision for a bare list of {slug, name, group, description}."""
        if not isinstance(text, str) or not text.strip():
            return _nothing()
        return _decision(_rank(self._trial(skills), text), hands_over(text))

    @_safely(list)
    def find(self, brain, query, limit=5, lang="", strict=False, skip=(), descriptions=None):
        """H15. `strict`: as demanding as the automatic hints."""
        index, picks = self._pick(brain, query, (), "", lang, skip, descriptions)[1:]
        limit = min(50, max(1, int(limit)))
        if strict:
            best = picks[0].score if picks else 0
            picks = [pick for pick in picks if pick.named or _fits(pick) and pick.score >= best * BESIDE]
        picks = [pick for pick in picks if pick.named or pick.score >= FIND]
        return [{**index.skills[pick.slug], "score": round(pick.score, 3), "coverage": round(pick.coverage, 3)}
                for pick in picks[:limit]]

    @_safely(lambda: None)
    def loaded(self, brain, slug, session):
        """The AI loaded a skill in a turn of the owner."""
        if not session or not slug or not isinstance(slug, str) or self._frozen() is not None:
            return
        brain = canonical_brain(brain)
        now, turn = self._clock(), self._turns.get((brain, session))
        with self._lock:
            self._working.put((brain, session), (slug, now))
            if not turn or now - turn.at > TURN_SECONDS or slug in turn.hit:
                return
            turn.hit.add(slug)
            learns = slug not in turn.shown and not turn.taught and teaches(turn.text)
            turn.taught = turn.taught or learns
        if slug in turn.shown:
            self._ledgers.of(brain).count([slug], used=1)
        elif learns:
            self._ledgers.of(brain).learn(slug, turn.text)

    @_safely(list)
    def learned(self, brain, slug):
        """H20. [{text, n, at}]."""
        return self._ledgers.of(canonical_brain(brain)).sentences(slug)

    @_safely(int)
    def forget(self, brain, slug, text=None):
        """H20. Drops one sentence, or all when `text` is None."""
        return self._ledgers.of(canonical_brain(brain)).forget(slug, text)

    @_safely(lambda: None)
    def flush(self):
        """Before the server stops: writes the counts that still wait."""
        self._ledgers.flush()

    # --- Inside ---

    def _pick(self, brain, text, before, session, lang, skip, descriptions):
        brain = canonical_brain(brain)
        if not isinstance(text, str) or not text.strip():
            return brain, None, []
        index, frozen = self._index(brain, lang, descriptions)
        if not index.skills:
            return brain, index, []
        ledger = {} if frozen else self._ledgers.of(brain).view()
        working = None if frozen or not session else self._working.get((brain, session))
        if working and self._clock() - working[1] > TURN_SECONDS:
            working = None
        before = [earlier for earlier in before or () if isinstance(earlier, str)]
        return brain, index, _rank(index, text, before, set(skip or ()), ledger, working and working[0])

    def _index(self, brain, lang, descriptions):
        frozen = self._frozen()
        if frozen is not None:
            return self._trial(_replaced(frozen, descriptions)), True
        key = brain, lang, tuple(sorted((descriptions or {}).items()))
        stamp = self._stamp(brain, lang)
        kept = self._indexes.get(key)
        if kept is None or kept[0] != stamp:
            kept = stamp, Index(_replaced(self._list(brain, lang) or (), descriptions), self._body)
            self._indexes.put(key, kept)
        return kept[1], False

    def _trial(self, skills):
        key = tuple(tuple(str(skill.get(part) or "") for part in ("slug", "name", "group", "description")) for skill in skills)
        index = self._trials.get(key)
        if index is None:
            index = Index(skills)
            self._trials.put(key, index)
        return index

    def _body(self, skill):
        if not skill.get("path"):
            return ""
        with open(skill["path"], encoding="utf-8-sig", errors="replace") as file:
            return self._split(file.read(2_000_000))


def _replaced(skills, descriptions):
    return [{**skill, "description": descriptions[skill["slug"]]} if skill.get("slug") in (descriptions or ()) else skill
            for skill in skills]


def _rank(index, text, before=(), skip=(), ledger=None, working=None):
    """All evidence together, best first."""
    if is_talk(text) and not any(pick.named for pick in index.rank(text, skip)):
        return []
    picks = {hit.slug: Pick(*hit, 0) for hit in index.rank(text, skip)}
    short = text if len(text) <= HEAD + TAIL else text[:HEAD]
    folded = is_plain(short)
    subject = content(short, folded)
    for slug, (shown, used, sentences) in (ledger or {}).items():
        if slug in skip or slug not in index.skills:
            continue
        pick = picks.get(slug) or Pick(slug, 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0, 0)
        if shown >= SHOWN_OFTEN and used * SHOWN_OFTEN < shown and not pick.named:  # named again and again, never taken
            pick = pick._replace(score=pick.score * TIRED, solid=pick.solid * TIRED)
        alike, times = 0.0, 0
        for exact, plain, count in sentences:
            known = plain if folded else exact
            share = 2 * len(known & subject) / ((len(known) + len(subject)) or 1)
            if len(known & subject) > 1 and share >= ALIKE and share > alike:
                alike, times = share, count
        if alike:
            pick = pick._replace(score=pick.score + LEARNED * alike, solid=pick.solid + LEARNED * alike,
                                 proof=pick.proof + 1,
                                 coverage=max(pick.coverage, alike), learned=times if alike >= LEARNED_SURE else 0)
        if pick.score:
            picks[slug] = pick
    called = any(pick.named for pick in picks.values())
    unclear = not called and (says_nothing(short) or weight_of(short) < UNCLEAR and not any(pick.solid >= SUGGEST for pick in picks.values()))
    if unclear and (before or working in index.skills):  # "làm tiếp đi": its few words choose nothing
        picks = {slug: pick for slug, pick in picks.items() if pick.learned}
        for at, earlier in enumerate(before):  # the nearest message that names a skill by itself decides, as it would alone
            alone = _rank(index, earlier, (), skip) if at < len(EARLIER) else ()
            if _good(alone):
                picks = {pick.slug: pick._replace(said=0, core=0.0, named=min(pick.named, 1)) for pick in alone} | picks
                before = before[at + 1:]
                break
    for earlier, share in zip(before, EARLIER):  # the rest of the past only settles near ties
        hits = index.rank(earlier, skip)
        share *= NEAR_TIE / max([1.0] + [hit.score for hit in hits])
        for hit in hits:
            if hit.slug in picks:
                picks[hit.slug] = picks[hit.slug]._replace(score=picks[hit.slug].score + share * hit.score)
    if working in index.skills and working not in skip:
        pick = picks.get(working) or Pick(working, 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0, 0)
        if unclear:
            picks[working] = pick._replace(score=pick.score + WORKING, solid=pick.solid + WORKING, proof=1, coverage=max(pick.coverage, WORKING))
        elif pick.score:
            picks[working] = pick._replace(score=pick.score + WORKING_CLEAR)
    return sorted(picks.values(), key=lambda pick: (-pick.named, -round(pick.score, 6), pick.slug))


def _weight(pick):
    """Evidence, less when it explains only a small part of the sentence."""
    return pick.score * pick.coverage ** 0.5


def _fits(pick):
    return pick.proof >= 1 and _weight(pick) >= SUGGEST


def _good(picks):
    best = max((pick.score for pick in picks), default=0)
    return [pick for pick in picks if pick.named or _fits(pick) and pick.score >= best * BESIDE][:SHOWN_MAX]


def _decision(picks, asked=False):
    good = _good(picks)
    if not good:
        return _nothing()
    first = good[0]
    second = max((pick.score for pick in picks[1:]), default=0.0)
    called = sum(pick.named > 0 for pick in picks)
    alone = all(pick.score <= first.score * SURE_RIVAL or asked and pick.score < first.score * CLOSE and pick.core <= first.core * CORE_RIVAL
                for pick in picks if pick is not first)
    sure = first.named == 2 and called == 1 or called < 2 and alone and (
        first.said >= SURE_SAID and first.core >= SURE_CORE and _weight(first) >= SURE or
        asked and first.core >= ASKED_CORE and _weight(first) >= SURE or first.said >= MANY_SAID and _weight(first) >= MANY_SURE or first.learned >= LEARNED_TIMES)
    return {"action": "load" if sure else "suggest", "slug": first.slug, "suggested": [pick.slug for pick in good],
            "score": round(first.score, 3), "second_score": round(second, 3), "coverage": round(first.coverage, 3)}
