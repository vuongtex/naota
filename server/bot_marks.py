"""Reads what the AI wrote: hidden marks, "I do not know", machine notices, leaked paths."""
import json
import re
from urllib.parse import unquote

from bot_text import as_text, attempt_now, fold, one_line, squash

NEED_HUMAN = "<!-- NAOTA_NEED_HUMAN: {} -->"
SILENT, OWNER = "[IM_LANG]", "[BAO_CHU]"
NEED_LIMIT = 500
NOTE_LIMIT = 300
NOTICE_LIMIT = 400

_NEED_OPEN = re.compile(
    r"(?P<tick>`{1,3}(?:html|xml)?\s*)?(?P<open>(?:<|&lt;)\s*!?\s*[-\u2013\u2014]*\s*|\[\s*)?"
    r"\bNAOTA[\s_\-]{0,3}NEED[\s_\-]{0,3}HUMAN(?![^\W_])\s*[:\uff1a]?\s*", re.I)
_CLOSE = re.compile(r"(?:-{2,}|[\u2013\u2014]-*)!?\s*(?:>|&gt;)")
_HIDDEN = re.compile(r"`{0,3}<!-{1,}\s*NAOTA(?:(?!-->).)*(?:-->`{0,3}|\Z)", re.I | re.S)
_SILENT = re.compile(r"[`*]*(?:[\[\u3010]\s*[IÍ]M[\s_\-]*L[AĂẶ]NG\s*(?:[\]\u3011)]|(?=\W|\Z))|\bIM_LANG\b\]?)[`*]*", re.I)
_OWNER = re.compile(r"[`*]*(?:[\[\u3010]\s*B[AÁ]O[\s_\-]*CH[UỦ]\s*(?:[\]\u3011)]|(?=\W|\Z))|\bBAO_CHU\b\]?)[`*]*", re.I)


def _join(before, after):
    """Close the hole a removed mark leaves, without a spare blank line."""
    before, after = before.rstrip(" \t"), after.lstrip(" \t")
    if not before.strip() or not after.strip():
        return (before + after).strip()
    if before.endswith("\n"):
        after = after[1:] if after.startswith("\n") else after
    elif not after.startswith("\n") and after[0] not in ".,!?;:)":
        before += " "
    return re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", before + after)


def _need_end(text, start, bracket):
    """Where the note ends and the customer's text goes on."""
    follow = _NEED_OPEN.search(text, start)
    other = text.find("<!--", start)
    stop = min([len(text)] + ([follow.start()] if follow else []) + ([other] if other >= 0 else []))
    if bracket:
        close = text.find("]", start, stop)
        return (close, close + 1) if close >= 0 else (stop, stop)
    close = _CLOSE.search(text, start, stop)
    while close:
        # "box 6 --> box 12 -->": the arrow inside the note is not the end.
        line_end = text.find("\n", close.end(), stop)
        later = _CLOSE.search(text, close.end(), stop if line_end < 0 else line_end)
        if not later:
            return close.start(), close.end()
        close = later
    return stop, stop


def take_need_human(text):
    """(text for the customer, note). The note is None without a mark, "" when empty."""
    text, note, at = as_text(text), None, 0
    found = _NEED_OPEN.search(text)
    while found:
        end, resume = _need_end(text, found.end(), (found["open"] or "").startswith("["))
        words = re.sub(r"(?:\s|`|-+!?>)+\Z", "", text[found.end():end])
        note = note or one_line(words, NEED_LIMIT)
        if found["tick"]:
            resume += re.match(r"\s*`{1,3}|", text[resume:]).end()
        before = text[:found.start()]
        text = _join(before, text[resume:])
        at = min(len(before.rstrip()), len(text))
        found = _NEED_OPEN.search(text, max(0, at - 1))
    return text, note


def take_silence(text):
    """(text without marks, kind, note). Kind is "", "silent" or "owner"."""
    text = as_text(text)
    kind = "owner" if _OWNER.search(text) else "silent" if _SILENT.search(text) else ""
    if not kind:
        return text, "", ""
    rest = _SILENT.sub(" ", _OWNER.sub(" ", text))
    return "", kind, one_line(rest, NOTE_LIMIT) if kind == "owner" else ""


def drop_hidden(text):
    """Last net: any hidden NAOTA block nobody recognised, closed or not."""
    if not _HIDDEN.search(text):
        return text
    return re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", _HIDDEN.sub("", text)).strip()


# The bot says about itself that it does not know or must hand over. Folded text.
_SELF = r"(?:\b(?:em|minh|shop|ben em|ben minh|toi|bot|chau|con)\b[^.!?\n]{0,25}?)"
_UNSURE = [re.compile(p) for p in (
    _SELF + r"\b(?:khong|chua|hong|ko|k) (?:co|tim thay|nam(?: duoc| ro)?|duoc cung cap|thay)\b[^.!?\n]{0,25}?\b(?:thong tin|du lieu|tai lieu)\b",
    r"\b(?:chua|khong) co (?:du |san )?thong tin (?:ve|cu the|chinh xac|chi tiet|nay|do|phan)\b",
    _SELF + r"\b(?:khong|chua|ko) (?:biet|ro|chac|nam ro|dam chac)\b(?! (?:y|anh|chi|ban|minh|cau|dang)\b)",
    _SELF + r"(?:xin phep )?(?:hoi|kiem tra|xac nhan|check) (?:lai )?(?:voi |anh |chi |ben )?(?:chu|quan ly|nhan vien|bo phan|phu trach|ky thuat|sep)",
    _SELF + r"\b(?:chuyen|bao|nhan) (?:lai |tin |loi |cau hoi |thong tin )*(?:nay |cua \w+ )?(?:cho|toi|den|sang|qua) (?:chu|quan ly|nhan vien|bo phan|nguoi phu trach|ky thuat|anh phu trach|chi phu trach)",
    r"\b(?:de|cho) (?:em|minh|chau) (?:xin phep )?(?:hoi|kiem tra|xac nhan) lai\b",
    r"\b(?:nhan vien|quan ly|chu shop|nguoi phu trach)\b[^.!?\n]{0,20} se (?:lien he|goi|nhan tin|phan hoi|tra loi)",
    r"\bi (?:do not|don.?t|dont) (?:know|have (?:that|this|any|enough|the) (?:\w+ )?(?:info|information|details?|data))\b",
    r"\bi(?:.?m| am) (?:not sure|unsure|not certain)\b(?! (?:what|which) you)",
    r"\b(?:let me|i.?ll|i will|i need to) (?:check|confirm|ask)\b[^.!?\n]{0,25}\b(?:with|the) (?:\w+ )?(?:team|staff|manager|owner|colleagues?)\b",
    r"\b(?:transfer|forward|pass|hand)\b[^.!?\n]{0,30} (?:to|on to|over to) (?:a |an |the |our )?(?:\w+ )?(?:human|staff|team|agent|manager|owner|colleague)",
    r"\bno (?:se|tengo (?:esa |esta )?informacion)\b|\bje ne sais pas\b",
    "\u6211\u4e0d\u77e5\u9053|\u4e0d\u592a?\u6e05\u695a|\u6ca1\u6709\u76f8\u5173\u4fe1\u606f|\u8f6c\u4eba\u5de5|\u308f\u304b\u308a\u307e\u305b\u3093|\u5206\u304b\u308a\u307e\u305b\u3093|\ubaa8\ub974\uaca0",
)]


def sounds_stuck(text):
    """A safety net for Agents that never write the mark. A miss is fine."""
    flat = " ".join(re.sub("[*_`]", "", fold(text)).split())
    return any(p.search(flat) for p in _UNSURE)


# Known openings of vendor messages. Alone they prove nothing: the rest must be machine talk too.
_VENDOR = r"(?:(?:claude|codex|gemini|openai|anthropic|grok)(?: ai| code)? )?"
_CODED = re.compile(_VENDOR + r"(?:api error(?: \([^)\n]*\))?:? ?\d{3}\b|(?:api|http) error(?=\s*(?:\Z|[\n:.,;({\u00b7-]))|"
                    r"error code:? \d{3}\b|http (?:error )?[45]\d\d\b|error:? \d{3}\b)")
_NOTICE = re.compile(
    _VENDOR + r"(?:[45]\d\d (?:too many requests|unauthorized|forbidden|bad gateway|service unavailable|internal server error|overloaded)|"
    r"(?:you.?ve |you have )?(?:hit|reached|exceeded) your (?:[\w-]+ ){0,3}(?:limit|quota)|"
    r"(?:usage|rate|session|weekly|5-hour|daily) limit (?:reached|exceeded|hit)|too many requests|"
    r"(?:you are |you.?re )?out of (?:extra |free )?(?:usage|credits|quota)|you exceeded your current quota|quota exceeded|insufficient[_ ]quota|resource[_ ](?:has been )?exhausted|"
    r"(?:your )?credit balance is too low|insufficient (?:credits?|balance)|payment required|"
    r"(?:invalid|incorrect|missing|no) (?:x-)?api[ -]key(?: (?:provided|found|configured|set))?|api[ -]key (?:is )?(?:not (?:valid|found|set|configured)|invalid|missing|expired)|"
    r"authentication[_ ](?:error|failed|required)|failed to authenticate|"
    r"(?:you are |you.?re )?not (?:logged|signed) in|(?:please )?run [`']?(?:/login|(?:claude|codex|grok)(?: auth)? login)[`']?|you (?:must|need to) (?:be (?:logged|signed)|log|sign) in|"
    r"(?:please )?(?:log|sign) (?:out and (?:log|sign) )?(?:back )?in(?: again)?|please (?:re-?authenticate|log ?in)(?: again)?|"
    r"(?:your )?(?:(?:oauth|access|refresh|auth|session|authentication) )*(?:token|session) (?:has |is |was )?(?:expired|revoked|invalid)|"
    r"your (?:access|refresh) token could not be refreshed|"
    r"(?:your )?log ?in (?:is |has )?(?:required|expired)|unauthorized|overloaded(?:_error)?|internal server error|service unavailable|"
    r"prompt is too long|input is too long|(?:maximum )?context[_ ]length exceeded|"
    r"this model.?s maximum context length|execution error|request timed out|connection error|fetch failed"
    r")(?=\s*(?:\Z|[\n:|.,;({!\u00b7\u2022\u2219-]|(?:please|because|to|and|or|at|on|using|resets?)\b|is \d+ tokens|for [\w.-]+(?: \([^)\n]*\))? in organization))")
_EXPLAINS = re.compile(r"\b(?:means?|meaning|refers? to|la gi|nghia la|tuc la|la loi|la thong bao|co nghia)\b")
_SENTENCE = re.compile(r".*?(?:[.!?](?=\s|\Z)|[\n;|\u00b7\u2022\u2219]|\Z)", re.S)

# Words vendors use. One word from outside this list and the reply goes to the customer, so
# words a shop may use (order, ship, open, available, price, we...) must never be added.
_TALK = frozenset("""
a about above access account accounts active additional administrator admin after again already an and another any api app are as ask at
auth authenticate authenticated authentication authorization automatically back balance be because been before beyond billing browser but by cache can
cannot capacity change check choose claude cli client code codex command concurrency concurrent configure connect connection console context
continue conversation could credential credentials credit credits current currently daily details did different disabled do docs does
due during either enable enabled engine enter environment error errors exceed exceeded exceeds exhausted exist existing expire expired expires extra
failed few file find for forbidden found free from gateway gemini generate get google grok groq has have header headers high higher hit hour hourly hours
if in increase incorrect info input instead insufficient internal into invalid is issue issues it its key keys later length level limit limited limits
link load log logged login logout long longer low lower make manage max maximum message messages minute minutes missing model models monthly
more must need needed network new next no not now obtain occurred of off ollama on once only openai openrouter opus or organization out output
over overloaded page paid pass permission permissions per plan plans platform please pro problem processing prompt provide provided
provider purchase quota quotas rate rates reach reached re reauthenticate reconnect recover reduce refresh refreshed region remaining request requested requests
require required requires reset resets resource response restart retry retrying rewind rpm run running second seconds secs server servers service session sessions
set settings setting shorter should sign signed signing skipped smaller sonnet haiku fable spend standard start status still subscribe subscription
switch support supported system team temporarily temporary terminal than that the their then this tier time timeout timed times to token tokens too tool tpm try turn type
unable unauthorized unavailable unexpected unknown until up update upgrade usage use used user using valid variable verify via view visit
wait was week what following press paste follow select option options click contact admins top reactivate resume complete step see weekly when which while will with window within workspace x you your yourself
many min tpd rpd bad denied rejected content fetch issued bearer
am pm noon midnight utc gmt est edt cst cdt mst mdt pst pdt ict today tomorrow
mon tue tues wed thu thur thurs fri sat sun monday tuesday wednesday thursday friday saturday sunday
jan feb mar apr may jun jul aug sep sept oct nov dec january february march april june july august september october november december
anthropic chatgpt deepseek supergrok supergrokheavy antigravity gpt cursor http https json oauth org request_id
""".split())
_MACHINE_BITS = re.compile(
    r"(?<![\w.-])(?:https?://)?(?:[\w-]{1,63}\.){0,5}(?:claude\.(?:ai|com)|anthropic\.com|openai\.com|chatgpt\.com|x\.ai|grok\.com|google\.com|google\.dev"
    r"|openrouter\.ai|groq\.com|deepseek\.com|ollama\.com)(?![\w.-]*\w@)(?:[/?#][^\s)>\]]*)?|"
    r"\b(?:africa|america|antarctica|asia|atlantic|australia|europe|indian|pacific|etc)/[a-z_/+\-0-9]+|"  # time zones
    r"\b(?:req|org|sk|proj|msg|gpt|claude|gemini|grok)[-_][\w.*-]+|\b[a-z]+(?:_[a-z]+)+\b")
_CLOCK = re.compile(r"\d+(?:am|pm|st|nd|rd|th|hr|hrs|min|mins|ms)?|(?:\d+[dhms])+")
# A software shop also tells its customers to sign in again. Only a trace of the AI engine or
# its plan makes that a notice.
_SIGN_IN = re.compile(r"\b(?:log|sign)(?: back)? ?in\b(?! (?:is |has )?(?:required|expired))")
_ENGINE_TRACE = re.compile(
    r"(?<![\w./])/[a-z]|\brun\b[^.\n]{0,20}\blog ?in\b|\{|\b[45]\d\d\b|"
    r"\b(?:claude|anthropic|codex|openai|chatgpt|gpt|gemini|antigravity|grok|supergrok|groq|openrouter|deepseek|ollama|"
    r"api|cli|oauth|tokens?|credentials?|limits?|quotas?|usage|credits?)\b")
_MONEY = re.compile(r"[$\u20ac\u00a3\u00a5\u20ab]\s*\d|\d\s*[$\u20ac\u00a3\u00a5\u20ab]")


def _without_json(text):
    """Error bodies hold any words at all; none of them is meant for a customer."""
    out, at = [], text.find("{")
    while at >= 0:
        try:
            end = json.JSONDecoder().raw_decode(text[at:])[1] + at
        except (ValueError, RecursionError):  # cut short: the body takes the rest of its line
            end = text.find("\n", at) if "\n" in text[at:] else len(text)
        out.append(text[:at])
        text = text[end:]
        at = text.find("{")
    return " ".join(out + [text])


def _only_machine_talk(low):
    if _MONEY.search(low):
        return False
    low = re.sub(r"n['\u2019]t\b", " not", _MACHINE_BITS.sub(" ", low))
    low = re.sub(r"['\u2019](?:ve|re|s|ll|d)\b", " ", low)
    return all(word in _TALK or word.rstrip("s") in _TALK or _CLOCK.fullmatch(word) or len(word) > 24 for word in re.findall(r"[^\W_]+", low))


def is_machine_notice(text, plan_notice=None):
    """The whole reply is the AI engine or the plan talking, not the bot.

    A notice followed by anything for the customer is a reply: losing an answer is worse
    than showing a notice, so every doubt lets the text go.
    """
    text = as_text(text).strip()
    if not text:
        return False
    plan = bool(attempt_now("plan notice", plan_notice, text, default=False))
    if len(text) > NOTICE_LIMIT and not plan:
        return False
    low = re.sub(r"\A[^\w{/]+", "", text.casefold())
    if re.match(r'\{\s*"(?:type"\s*:\s*"error"|error")', low):
        return _only_machine_talk(_without_json(low))
    if _SIGN_IN.search(low) and not _ENGINE_TRACE.search(low) and not _MACHINE_BITS.search(low):
        return False
    low = _without_json(low)
    if fold(low) != low or _EXPLAINS.search(low):  # accents mean a sentence for a customer
        return False
    coded = _CODED.match(low)
    if coded:
        rest = low[coded.end():]
        # After "API Error: 500" the vendor's message runs to the end of its sentence, in any words.
        if "api" in coded[0] and ":" in coded[0] + rest[:1]:
            rest = rest[_SENTENCE.match(rest.lstrip(": ")).end() + len(rest) - len(rest.lstrip(": ")):]
        return _only_machine_talk(rest)
    opening = _NOTICE.match(low)
    return bool(opening or plan) and _only_machine_talk(low[opening.end():] if opening else low)


_SEEN_OR_HEARD = ("images", "photos", "image", "photo", "voice", "audio", "video", "videos")
_MEDIA_FILE = re.compile(r"\.(?:jpe?g|png|gif|webp|bmp|heic|mp3|m4a|aac|amr|ogg|oga|opus|wav|mp4|mov|webm|mkv|3gp)\b", re.I)


def has_media(text, meta):
    """Does the message bring a picture, a voice or a video? Channels put it in meta or in a file line."""
    if any(meta.get(name) for name in _SEEN_OR_HEARD):
        return True
    lines = re.findall(r"\[[^\n]*(?:đã tải về|downloaded to)\s*:[^\n]*\]", as_text(text), re.I)
    return bool(_MEDIA_FILE.search(" ".join(lines + [str(meta.get(name) or "") for name in ("media", "files")])))


def _slashes(text):
    return re.sub(r"/{2,}", "/", unquote(as_text(text)).replace("\\", "/")).casefold()


def leaked_folder(text, folders):
    """The first real server folder the text names, or empty."""
    flat = _slashes(text)
    for folder in folders or ():
        folder = as_text(str(folder)).strip()
        want = _slashes(folder).rstrip("/")
        if len(want) < 6 or want not in flat:
            continue
        if re.search(r"(?<![\w.~-])" + re.escape(want) + r"(?![\w-])", flat):
            return folder
    return ""


def is_stuck(reply, failed=False, need_human=False, docs_only=False, reads_docs=False, found=True):
    """Did this turn show something the bot does not know?"""
    return bool(failed or need_human or sounds_stuck(reply) or (docs_only and not reads_docs and not found))


def same_question(text):
    """Key that groups one question however it is typed."""
    return squash(text) or one_line(text)
