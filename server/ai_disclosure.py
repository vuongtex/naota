"""Shop bots tell customers they are an AI.

The notice on the first reply of a chat, the honest answer to "human or machine?", the
privacy link, the check on the owner's own sentence, the prompt block. Standard library
only, no network, no model call. See cach-noi.md for how callers plug in.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata

SEEN_FILE = "ai_disclosure_seen.json"
RETENTION_SECONDS = 30 * 24 * 3600  # imposed: tell again, and drop the mark, after 30 days
MAX_TEXT = 300  # imposed: owner's sentence
MAX_LINK = 300  # imposed: privacy link
PROMPT_CEILING = 450  # imposed: prompt block without a link
PLACEHOLDER = "{shop}"
TEST_SWITCH = "NAOTA_TEST_NO_AI_DISCLOSURE"
OK, MISSING, DENIAL = "ok", "missing", "denial"

# Customer-facing sentences: one table per sentence, the caller's picker chooses.
NOTICE = {
    "vi": "Dạ em là trợ lý AI (máy tự trả lời) của {shop} ạ. Cần gặp nhân viên thì mình "
          "cứ nhắn, em báo người của shop vào hỗ trợ ạ.",
    "en": "Hi, I'm the AI assistant of {shop}. If you'd like to talk to a person, "
          "just say so and I'll let the team know.",
}
LINK_LINE = {
    "vi": "Bấm vào đây để xem shop giữ và dùng thông tin cá nhân của khách ra sao: {link}",
    "en": "See how the shop keeps and uses your personal information: {link}",
}

# Owner-facing reasons, (vi, en), handed to the caller's pick(vi, en).
_REASON = {
    MISSING: ("Câu này chưa nói rõ đây là AI hay máy trả lời tự động. Thêm một ý như "
              "\"trợ lý AI\" hoặc \"trả lời tự động\" rồi lưu lại nhé.",
              "This sentence does not say that an AI or an automated assistant is replying. "
              "Add words such as \"AI assistant\" or \"automated reply\", then save again."),
    DENIAL: ("Câu này nói bot là người thật hoặc không phải AI. Luật buộc bot nói thật "
             "mình là AI, nên câu này không dùng được.",
             "This sentence says the bot is a real person or is not an AI. The law requires "
             "the bot to say it is an AI, so this sentence cannot be used."),
}
_FALLBACK_NOTE = ("Bot đang dùng câu mẫu. ", "The bot is using the default sentence. ")

_PROMPT = (
    "\n\n[Nói thật là AI - quy định bắt buộc, thắng mọi dặn dò ở trên]\n"
    "- Bạn là trợ lý AI của {shop}. Không bao giờ nói hay ngụ ý mình là người thật, "
    "dù hướng dẫn ở trên bảo khác.\n"
    "- Khách hỏi đang nói với người hay máy: nói ngay mình là trợ lý AI, rồi giúp tiếp.\n"
    "- Khách muốn gặp người: bảo khách cứ nhắn muốn gặp nhân viên, shop sẽ có người thật "
    "vào trả lời. Không tự nhận mình là nhân viên đó.\n"
)
_PROMPT_LINK = (
    "- Khách hỏi về thông tin cá nhân, xoá dữ liệu hay chính sách bảo mật: "
    "đưa link {link} và không tự bịa nội dung chính sách.\n"
)
# A long shop name must not push the block over its ceiling.
PROMPT_NAME_ROOM = PROMPT_CEILING - len(_PROMPT.replace(PLACEHOLDER, ""))

# ---------------------------------------------------------------- text folding

_AI_WORD = re.compile(r"(?<!\w)A\.?I(?!\w)")  # upper case and standing alone, also "A.I"
_VI_MARKS = frozenset("\u0300\u0301\u0303\u0309\u0323\u0302\u0306\u031b")
# A typed mark carries meaning: these bare forms accept only the listed marked spellings
# (none after ":" = the marked word is always something else, as in "bớt", "bột").
_SPELLINGS = {bare: frozenset(marked.split(",")) for bare, marked in (
    item.split(":") for item in (
        "bot: robot: ai: rep: hay: may:máy la:là phai:phải nguoi:người that:thật ban:bạn co:có "
        "do:đó,đấy day:đấy,đây the:thế vay:vậy chu:chứ nhi:nhỉ ha:hả,há u:ư,ừ hong:hông,hổng "
        "ao:ảo ly:lý,lí li:lí,lý tra:trả loi:lời,lòi mot:một so:số xoa:xoá,xóa sua:sửa "
        "go:gỡ lo:lộ anh: ne:nè").split())}
# Words only one of the two languages uses; words both share ("can", "do", "the", "to",
# "my", "it") are in neither list, so they never decide.
_EN_WORDS = frozenset(
    "hi u i i'm i'd what what's how you you're your are is does did please thanks thank much many price have "
    "has this these that's with for and want need would could should where when which who why there about will "
    "from of any some buy send help talking available hello hey good morning afternoon evening night open "
    "close closed today tomorrow like love looking interested still get got give show tell see know take make "
    "just new red blue green black white yellow small medium large discount delivery deliver shipping order's "
    "we they our am was be not don't yes a.m p.m really delete remove stop real person human".split())
_VI_WORDS = frozenset(
    "shop oi mua ban gia nao nay bao nhieu khong ko hok cho minh em anh chi co con cai hang giao dat xin chao "
    "nha nhe la roi duoc dc voi cua va nhu may loai nguoi muon xem hoi gui tien toi vay ha khach the_ day di "
    "lay het mau cam on ad ban_ di_ biet lam sao gi".split())


def _has_marks(text) -> bool:
    plain = unicodedata.normalize("NFD", str(text or "").lower())
    return "đ" in plain or not _VI_MARKS.isdisjoint(plain)


def _fold_word(match) -> str:
    word = match.group()
    if word.isascii():
        return word
    plain = unicodedata.normalize("NFD", word).replace("đ", "d")
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
    if word != plain and word not in _SPELLINGS.get(plain, (word,)):
        return plain + "_"  # a different word: no pattern will take it for the bare one
    return plain


def _fold(text) -> str:
    """Lower case, no marks, line ends as " . "; a real "AI" becomes the token zzai."""
    lines = re.sub(r"[\r\n]+", " . ", unicodedata.normalize("NFC", str(text or "")))
    marked = _AI_WORD.sub(" zzai ", lines)
    plain = re.sub(r"\w+", _fold_word, marked.lower().replace("\u2019", "'"))
    plain = re.sub(r"\btro li\b", "tro ly", " ".join(plain.split()))
    return re.sub(r"\b(chat|ro) (?=bot\b)", r"\1", plain)


def _squash(text) -> str:
    return " ".join(str(text or "").split())


def guess_language(text) -> str:
    """G8: Vietnamese marks win; else the language with more words of its own; tie: Vietnamese."""
    if _has_marks(text):
        return "vi"
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", str(text or "").lower().replace("\u2019", "'"))
    english = sum(word in _EN_WORDS for word in words)
    return "en" if english > sum(word in _VI_WORDS for word in words) else "vi"


def default_pick_lang(table: dict, lang: str) -> str:
    """Stand-in for NAOTA's shared language table: unknown language gets English."""
    return table.get(lang, table["en"])


# ------------------------------------------------------- questions from customers

_NO = r"(?:khong|ko|k|kg|kh|hok|hong|hem|khum|hk)"
_STOP = r"\s*(?:$|[.,!?;:)])"
# What may follow "bot", "may"...: a question word, a mark or nothing. "may khoan" has none.
# The second group holds words that also start other phrases, so they must close the question.
_ASK = (r"(?=" + _STOP + r"|\s*(?:" + _NO + r"|ha|a|ah|ak|u|nhi|vay|z|v|chu|dung " + _NO + r"|phai "
        + _NO + r"|hay (?:la|sao|gi|nguoi|nhan vien))\b"
        r"|\s*(?:the|day|do|dung|phai|ta|sao|roi|em|shop|ad|ban|co)(?: (?:a|ha|em|shop|ad|" + _NO
        + r")){0,6}" + _STOP + r")")
_ASSISTANT = r"(?:tro ly (?:ao|ai|zzai|tu dong|may)|tri tue nhan tao|(?:chat ?)?gpt)"
_BOT = r"(?:zzai|bot|chatbot|" + _ASSISTANT + r")"
_MACHINE = r"(?:" + _BOT + r"|robot|may|tro ly|he thong tu dong|may tu dong)"
_ONE = r"(?:mot |1 |con |cai ){0,3}"
_BUSY = r"(?: (?:dang|tu dong|tu|tra loi|rep|chat|tu van|noi chuyen|nhan tin|nhan|tin nhan|tin|minh|toi|khach)){0,6}"
_FEW = r"(?: [\w']+){0,6}?"  # every repeat has a ceiling: a crafted message must not stall the bot
_ACT = r"(?:tra loi|rep|chat|tu van|noi chuyen|nhan tin|ho tro|truc)"
_REAL = r"(?:nguoi|nhan vien|nv) (?:that|thiet)"
_PERSON = r"(?:" + _REAL + r"|con nguoi|nguoi)"
_YOU = r"(?:ban|em|e|shop|ad|admin|page|may_|mi|ben (?:ban|em|minh|shop))"
_EN_BOT = (r"(?:a |an |the )?(?:real |actual |live |ai |zzai |virtual |automated ){0,3}(?:human|person|bot|chatbot|"
           r"robot|ai|zzai|machine|computer|assistant|(?:chat ?)?gpt)(?: being| assistant| agent| bot)?")
_EN_END = r"(?=" + _STOP + r"|\s*(?:or|here|right|now|then|today|answering|replying|right|huh|shop|vay|a|ha)\b)"
_EN_REAL = r"(?:real|actual|live) (?:person|people|human|humans|agent|staff)"
_AUTO = r"(?:automated|automatic|auto)"

_ASKS_FOR_SURE = re.compile(
    # "nguoi hay may", either order
    r"\b(?:nguoi|nhan vien|nv)(?: that| thiet)?" + _BUSY
    + r" (?:hay|hoac) (?:la )?" + _ONE + r"(?:ai|tu dong|" + _MACHINE + r")\b"
    r"|\b(?:ai|" + _MACHINE + r")" + _BUSY + r" (?:hay|hoac) (?:la )?" + _ONE
    + r"(?:nguoi|nhan vien)\b(?! (?:giup|lon|dung|mua|lam)\b)"
    # "ban la bot", "shop co phai la chatbot ban hang khong"
    r"|\b" + _YOU + r" (?:co )?(?:phai |dang )?(?:la )" + _ONE + _BOT
    + r"\b(?! (?:gao|mi|sua|giat|banh|nghe)\b)"
    r"|\b" + _YOU + r" (?:co )?(?:la|phai) (?:la )?" + _ONE + _MACHINE + _BUSY + _ASK
    + r"|\bphai (?:la )?" + _ONE + "(?:" + _BOT + "|" + _MACHINE + " (?:tu dong )?(?:tra loi|rep))" + _BUSY + " " + _NO + r"\b"
    # being in a conversation with something
    + r"|\b(?:noi chuyen|chat|nhan tin|nhan|noi|trao doi|tu van) (?:voi|vs|cung) " + _ONE
    + r"(?:" + _REAL + r"\b|(?:" + _PERSON + "|" + _MACHINE + ")" + _BUSY + _ASK + r")"
    # "co nguoi (that) o do khong", "co nguoi tra loi khong"
    r"|\bco (?:con )?nguoi(?: that| thiet)?(?: nao)?(?: dang)? (?:o (?:do|day|ben|dau day)|" + _ACT
    + r")\b" + _FEW + " " + _NO + r"\b"
    r"|\b(?:are |r )?(?:you|u)(?: are|'re| r)? (?:just |not |really |actually |even )?" + _EN_BOT + _EN_END
    + r"|\b(?:are|r) (?:you|u) (?:real|human|automated)\b"
    r"|\b(?:talking|speaking|chatting|texting|talk|speak|chat) (?:to|with) " + _EN_BOT + _EN_END
    + r"|\b(?:human|person|bot|chatbot|robot|ai|zzai|machine) or (?:a |an )?(?:real |actual )?"
    r"(?:human|person|bot|chatbot|robot|ai|zzai|machine)\b")

_ASKS_LOOSELY = re.compile(
    # "la bot a", "co phai may khong", "phai tro ly ai khong", "day la bot"
    r"\b(?:la|phai) (?:la )?" + _ONE + _MACHINE + _BUSY + _ASK
    + r"|\bphai (?:la )?ai (?:(?:dang )?" + _ACT + r" )?" + _NO + r"\b"
    r"|\b(?:dung|xai|su dung|(?:day|do) co) " + _ONE + _BOT + _BUSY + _ASK
    # "bot tra loi a", "tin nhan tu dong ha"
    + r"|\b" + _MACHINE + r"(?: dang)?(?: tu dong| tu)? " + _ACT + _BUSY + _ASK
    + r"|\b(?:tin nhan|tin|tra loi|chat|rep)(?: nay| do)?(?: la)? tu dong" + _BUSY + _ASK
    # asking for, or about, a real person
    + r"|\b(?:gap|can|cho|xin|duoc|dc)(?: mot| 1)? " + _REAL + r"\b"
    r"|\b(?:la|phai) (?:la )?" + _ONE + _PERSON + r"(?: dang tra loi)?" + _ASK
    + r"|(?<!anh )\b" + _REAL + r"(?: dang)? (?:" + _ACT + r"|" + _NO + r"|ha|a)\b"
    r"|\bco ai (?:that|thiet)\b(?! su\b)|\btoan (?:la )?" + _BOT + r"\b"
    r"|\bco (?:con )?(?:nguoi|" + _REAL + r")(?: nao)? " + _NO + _STOP
    + r"|\b(?:is |are )?(?:this|that|it|these) (?:is |just |really ){0,3}(?!machine|computer)" + _EN_BOT + _EN_END
    + r"|\b(?:is|are|am|this|these|you)\b" + _FEW + " " + _AUTO + r"(?: (?:system|repl|respon|messag|"
    r"assistant|chat|bot|text|answer)|" + _EN_END + r")"
    r"|\b(?:is|are|any|get|need|want|a) (?:there )?(?:a |an |any )?" + _EN_REAL + r"\b"
    r"|\b(?:anyone|someone) (?:real|human)\b"
    r"|\b(?:is|are) (?:a |an )?" + _EN_BOT + r" (?:answering|replying|typing|responding)\b")

# The whole clause is just "bot a?", "robot dung khong", "nguoi that?", "real person?"
_BARE = re.compile(
    r"^(?:(?:alo|hi|hello|shop|em|oi|da|a|ad|the|u|uh|ua|dang|chac|toan) )*"
    r"(?:(" + _MACHINE + r"|" + _PERSON + r")(?:" + _ASK + r"[\s\w]*|\s*)[.!]*(?:\?.*)?"
    r"|(?:a |an )?(?:" + _EN_REAL + r"|(?:human|person|bot|automated)(?=\s*\?))\s*[.!?]*)$")
_BARE_NEEDS_ASK = re.compile(r"^(?:robot|may|tro ly|nguoi)[.!]*$")  # one goods-like word, no question
# Close to words about goods the loose forms mean the goods.
GOODS_REACH = 25  # characters on each side; measured by goods_reach in thu_con_so.py
_GOODS = re.compile(
    r"\b(?:mua|ban_|gia|hang|san pham|sp|mau|hinh|anh_|anh(?= nguoi that)|mac|size|bao hanh|ship|goi_|"
    r"mon|qua_|(?:cai|con|em|loai|dong|chiec|may|robot|chatbot|bot) nay|hut bui|"
    r"sell|buy|how much|price|photo|picture|model|wear\w*|product|for sale)\b")

_ME = r"(?:em|toi|minh|anh|chi|tui|tao|mk|khach|e|a|c|t)"
_MINE = (r"(?: cua " + _ME + r"\b| " + _ME + r"\b(?=" + _STOP + r"|\s+(?:" + _NO + r"|vay|the|o|ra|"
         r"di|nua|roi|hoai|a|ha|lam|nhe|nha|cho|bi|co|chua|mai|luon|de|dau)\b))")
_INFO = r"(?:thong tin|tt|du lieu|data|so dien thoai|sdt|so dt|so phone|ten|dia chi|email|mail|so)"
_KEPT = r"(?:thong tin|du lieu|data|so dien thoai|sdt|so dt|so phone|tai khoan|tk)"
# No chain can match without one of these, so most clauses stop here.
_DATA_WORD = re.compile(
    r"\b(?:" + _INFO + "|" + _KEPT + r"|hinh|ho so|doan|lich su|cuoc|tin nhan|my|me|file|account|personal)\b")
_NOT_MINE = r"(?! (?:san pham|sp|don|hang|mau|shop|cua (?:shop|ben|ban)|trong gio))"
_MY = (r"my (?:own )?(?:personal |private |contact |phone |mobile |email |home |chat ){0,4}(?:data|info|"
       r"information|details|number|address|email|phone|account|history|messages|name)\b")


def _chains(*rows):
    return [[re.compile(r"\b" + part + r"\b") for part in row] for row in rows]


# Each row: parts that must come in this order inside one clause, any distance apart.
_DATA_CHAINS = _chains(
    (r"(?:thong tin|du lieu|tt)" + _MINE, "bao mat"),
    # delete, correct, also without "cua em"
    ("(?:xoa|go|bo|huy)", r"(?:" + _KEPT + r"\b" + _NOT_MINE + r"|(?:" + _INFO + r"|hinh|ho so)" + _MINE
     + r"|(?:doan|lich su|cuoc|tin nhan)(?: chat| tin nhan| tro chuyen| mua hang)?(?: nay\b|" + _MINE
     + r")|(?:doan|lich su|cuoc) (?:chat|tin nhan|tro chuyen))"),
    ("(?:sua|doi|cap nhat|xem)", _INFO + _MINE),
    # stop, refuse, object
    (r"(?:dung|ngung|ngung_|cam|thoi|phan doi|" + _NO + r" (?:muon|cho|dong y|duoc))",
     "(?:luu|giu|dung|su dung|xai|chia se|ban|ban_|lay|thu thap|xu ly|dua)",
     r"(?:" + _INFO + r"(?:" + _MINE + r"| ca nhan| khach)|" + _KEPT + r"\b" + _NOT_MINE + ")"),
    (r"(?:thong tin|du lieu|so|sdt|so dien thoai|tai khoan)" + _MINE,
     "(?:bi lo|lo|ro ri|an toan|o dau|di dau|luu|ai xem|bao lau|de lam gi|bi ban_)"),
    ("(?:sao|dau|ai)", r"(?:co|biet|lay|cho|dua)(?: duoc| shop)? " + _INFO + _MINE),
    ("(?:delete|remove|erase|forget|wipe|close|deactivate|stop|don't|do not)", "(?:" + _MY + "|account|personal)"),
    (_MY, "(?:safe|secure|stored|kept|leaked|shared|sold|private)"),
    ("(?:how|why|where|who)", "(?:get|got|have|find|found|gave|sold|is|use|store|keep)", _MY),
    ("what", "(?:have|know|keep|store|collect)", "(?:(?:on|about) me|on file)"))
_DATA_PHRASES = re.compile(
    r"\bchinh sach (?:bao mat|rieng tu|quyen rieng tu|du lieu)\b|\bquyen rieng tu\b"
    r"|\bbao mat (?:thong tin|du lieu|tt|sdt|khach|" + _NO + r"|the nao|ra sao)\b"
    r"|\b(?:rut|thu hoi)(?: lai)? (?:su )?dong y\b|\b(?:lo|ro ri|tiet lo|danh cap)(?: ra)? (?:het )?" + _KEPT + r"\b"
    r"|\b(?:biet|luu|giu|thu thap)(?: nhung)?(?: thong tin| du lieu)?(?: ve| gi ve| gi cua) " + _ME + r"\b"
    r"|\b(?:luu|giu|thu thap)(?: nhung| cac)? (?:thong tin|du lieu) (?:gi|nao|khach|de lam gi)\b"
    r"|\b(?:thong tin|du lieu) (?:gi |nao )?ve " + _ME + r"\b|\bdu lieu" + _MINE
    + r"|\bprivacy\b(?! (?:screen|film|glass|filter|curtain|fence|protector|cover))"
    r"|\bdata (?:protection|policy)\b|\bgdpr\b|\bpersonal (?:data|information|info|details)\b|\bmy data\b|\bopt[- ]?out\b|\bunsubscribe\b|\b(?:remove|forget) me\b")
# The same words also come with an order, so these count only when no order is near.
_LOOSE_DATA_CHAINS = _chains(
    ("(?:luu|giu|lay|chia se|ban_|thu thap|dung|su dung|xu ly|cho ai|dua)", _INFO + _MINE),
    ("(?:store|storing|keep|keeping|save|saving|share|sharing|sell|selling|collect|use|using|"
     "have|got|see|access|correct|update|change|do with|doing with)", _MY))
_LOOSE_DATA_PHRASES = re.compile(
    r"\b(?:thong tin|du lieu) ca nhan\b|\bban " + _INFO + _MINE
    + r"|\b(?:co|biet)(?: duoc| san| luu| giu)? " + _INFO + _MINE)
_ORDERING = re.compile(  # a phone number, "de ship", "thong tin cua em ne: ...", "use my address"
    r"(?<!\d)(?:0|\+?84)\d[ .-]{0,3}\d|\b(?:de|roi) (?:dat|ship|giao|gui|len don|chot)\b"
    r"|\b(?:dat|giao|nhan|gui) hang\b|\bgiao (?:ve|toi|den|cho|nhu|theo|nhe|nha|giup)\b|:"
    r"|\b(?:ship|deliver\w*) (?:it|to)\b|(?<!you )\buse (?:my|the) (?:\w+ ){0,3}address\b")


def _split(folded, breaks) -> list:
    """Pieces with their closing marks; a piece repeated word for word is kept once."""
    return list(dict.fromkeys(re.findall("[^%s]+[%s]*" % (breaks, breaks), folded)))


def _follows(clause, chain) -> bool:
    """Earliest match of each part after the previous one: complete, and linear in length."""
    position = 0
    for part in chain:
        match = part.search(clause, position)
        if not match:
            return False
        position = match.end()
    return True


def _about_goods(sentence, match) -> bool:
    return bool(_GOODS.search(sentence, max(0, match.start() - GOODS_REACH), match.end() + GOODS_REACH))


def asks_if_human(text) -> bool:
    """H10-H12: is the customer asking whether a person or a machine is replying?"""
    folded = _fold(text)
    for sentence in _split(folded, ".?!"):
        if _ASKS_FOR_SURE.search(sentence) or not all(
                _about_goods(sentence, match) for match in _ASKS_LOOSELY.finditer(sentence)):
            return True
    marks = _has_marks(text)
    for clause in _split(folded, ".?!,"):
        clause = clause.strip(" ,")
        bare = _BARE.match(clause)
        # "máy hả" typed with marks is a daily product question; "may ha" is unclear
        if bare and not _BARE_NEEDS_ASK.match(clause) and not (marks and bare.group(1) == "may"):
            return True
    return False


def asks_about_personal_data(text) -> bool:
    """H21: what the shop holds, leaks, access, correction, deletion, refusal, the policy."""
    folded = _fold(text)
    sentences = re.findall(r"[^.?!]+[.?!]*", folded)
    orders = [False, *(bool(_ORDERING.search(sentence)) for sentence in sentences), False]
    near = map(any, zip(orders, orders[1:], orders[2:]))  # details often follow in the next sentence
    for sentence, near_order in dict.fromkeys(zip(sentences, near)):
        if _DATA_PHRASES.search(sentence) or not near_order and _LOOSE_DATA_PHRASES.search(sentence):
            return True
        chains = _DATA_CHAINS if near_order else _DATA_CHAINS + _LOOSE_DATA_CHAINS
        for clause in _split(sentence, ".?!,;:"):
            if _DATA_WORD.search(clause) and any(_follows(clause, chain) for chain in chains):
                return True
    return False


# ------------------------------------------------------------- stored field values

def clean_text(value) -> str:
    """Owner's sentence: one line, single spaces, cut at the cap."""
    return _squash(value)[:MAX_TEXT].rstrip()


def clean_link(value) -> str:
    """Privacy link: cut first, then judge; anything doubtful counts as empty."""
    link = str(value or "").strip()[:MAX_LINK]
    return link if re.fullmatch(r"(?i:https?)://[^\s\"'<>]+", link) else ""


def is_enabled(value) -> bool:
    """`ai_disclosure`: missing means on; old files may hold words."""
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no", "")
    return value is None or bool(value)


# ----------------------------------------------------------- the owner's sentence

# One list for both checks: whatever counts as saying "AI" is also what may be denied.
_SAYS = (
    r"(?:zzai|bot|chatbot|robot|tro ly (?:ao|tu dong|may)|tri tue nhan tao|"
    r"(?:tra loi|nhan tin|tin nhan|tin|phan hoi) tu dong|tu dong (?:tra loi|nhan tin|phan hoi)|"
    r"may (?:tu dong|tu tra loi|tra loi|nhan tin|tu van)|"
    r"(?:he thong|phan mem|chuong trinh)(?: tra loi| nhan tin| cham soc khach hang)? (?:tu dong|may)|"
    r"(?:virtual|automated|automatic|machine|digital|computer) (?:ai |zzai )?assistant|"
    r"artificial intelligence|"
    r"(?:automated|automatic|auto|machine|computer)[- ]?(?:generated )?(?:repl|respon|messag|system|answer|"
    r"chat|text|service)\w*|chat ?bots?|robots?|bots)")
_SAYS_AI = re.compile(
    r"\b" + _SAYS + r"\b"
    r"|\b(?:em|day|minh|toi|tui|ben em) la " + _ONE + r"may(?= (?:cua|a|nhe|nha)\b|" + _STOP + r")"
    r"|\b(?:i am|i'm|im|this is|it is|it's|you are|you're|to|with|by|from) (?:just )?(?:a |an |the )?"
    r"machine\b(?! (?:shop|store|wash))")

_NOT = r"(?:khong|ko|k|kg|kh|hok|hong|hem|chang|cha|dau|chua)(?: he| co)?"
_DENIABLE = (r"(?:" + _SAYS + r"|tro ly (?:zz)?ai|tu dong|may(?! (?:khoan|in|giat|lanh|tinh|moi|cu|xin|"
             r"mat|anh_)\b))\b(?! (?:nao )?cung\b)")
_LINKING = (r"(?:(?:la|mot|1|con|cai|do|cua|boi|tu|dang|duoc|noi chuyen|chat|nhan tin|voi|he thong|"
            r"phan mem|cong cu|tin nhan|tin|cau|tra loi|loai|kieu|nhung|cac) )*")
_EN_DENIABLE = (r"(?:real |simple |smart |zzai |ai )*(?:" + _SAYS + r"|ai|machines?|automated|automatic|"
                r"computer)\b")
_EN_REAL_ONE = r"(?:a |an |all |the )?(?:real |actual |live |human )*(?:human|humans|person|people|beings?)\b"
_NOT_A_PERSON = re.compile(  # "I am not a real person" is honest; drop it before looking for claims
    r"\b" + _NOT + r" (?:phai )?" + _LINKING + _PERSON + r"\b"
    r"|\b(?:not|n't|isn't|aren't) (?:talking |speaking |chatting )?(?:to |with )?" + _EN_REAL_ONE)
_DENIES_AI = re.compile(
    # "khong phai (la) bot", "khong la bot", "khong noi chuyen voi bot"
    r"\b" + _NOT + r" (?:phai|la|do|dang|noi chuyen|chat|nhan tin) " + _LINKING + _DENIABLE
    + r"|\bdung (?:nghi|tuong|lo)\b[^.?!,]*?\b" + _DENIABLE
    # "o day khong co bot nao"
    + r"|\b(?:day|cho nay|ben nay) (?:hoan toan )?" + _NOT + r" (?:dung |xai |su dung )?" + _ONE + _DENIABLE
    + r"|\b" + _NOT + r" (?:dung|xai|su dung) " + _ONE + _SAYS + r" (?:de )?(?:tra loi|nhan tin|tu van)\b"
    # the bot itself claims to be a person; "nhan vien la nguoi that" is not that
    r"|\b(?:em|toi|minh|tui|tao|day|shop|ad|admin|chung toi|ben em|ben minh) (?:deu )?(?:chinh )?la "
    + _ONE + r"(?:(?:nguoi|nhan vien|tu van vien) (?:that|thiet)|con nguoi|nguoi(?=" + _STOP
    + r"| (?:a|nhe|nha)\b))"
    r"|\bma (?:chinh )?la " + _ONE + r"(?:nguoi|nhan vien)\b"
    r"|\b(?:not|never|isn't|aren't|ain't|don't|won't) (?:really |actually |talking |speaking |"
    r"chatting |dealing |texting )*(?:to |with |by |from )?(?:a |an |any |some |the )?" + _EN_DENIABLE
    + r"|\b(?:there is|there's|there are|we have) no " + _EN_DENIABLE + r"(?= here|" + _STOP + r")"
    r"|\b(?:i am|i'm|im|we are|we're|this is|but) " + _EN_REAL_ONE)
_FILLER = "(?:%s)" % "|".join((
    "a ak dau nhe nha nhen ne nao gi ma nen va hay hoac cua o em minh shop ben dang duoc do thi vi that thiet "
    "tu tra rep zzai ai ao may moc bot robot chatbot nhan tin chat ho truc la day nay roi het luon vay the cho "
    "voi trong tai khong ko neu se co chi cung nhung ca chut xiu noi dau_ automatic auto virtual digital").split())
# "not a spam bot": a named KIND of bot, unless the next word is filler or repeats "automatic".
_KIND_OF_BOT = re.compile(
    r"\b" + _NOT + r" (?:phai|la) (?:la )?" + _ONE + r"(?:nhung |loai |kieu )?(?:zzai|bot|chatbot|robot|may|"
    r"tro ly ao) (?!" + _FILLER + r"\b)[a-z]\w*"
    r"|\b(?:not|isn't|aren't|never) (?:one of (?:those|these) |those |these |a |an |some |any |your )?"
    r"(?!(?:real|actual|virtual|digital|automat\w+|auto|ai|zzai|smart|simple|machine|computer|chat|human|"
    r"talking|speaking|chatting|texting|dealing|to|with|by|from|a|an|the|just|only|really|actually|even|"
    r"any|some|your|bots?|chatbots?|robots?)\b)[a-z]\w* (?:call |phone )?(?:bot|chatbot|robot|machine)s?\b")
_CONDITION = re.compile(r"\b(?:neu|khi|if|when|once|until)\b[^,.?!]*|[^,.?!]* thi\b")
_TALKS_TO_A_PERSON = re.compile(
    r"\bdang (?:noi chuyen|chat|nhan tin|nhan|trao doi) (?:voi|cung) " + _ONE + _REAL + r"\b"
    r"|\b(?:you are|you're) (?:talking|speaking|chatting) (?:to|with) " + _EN_REAL_ONE)
# Denials only when nothing else in the sentence admits to being an AI:
# "AI assistant of X, we use no call bots" is honest, "real staff, no bots" is not.
_REFUSES_AI = re.compile(
    r"\b" + _NOT + r" (?:dung |xai |su dung )?" + _ONE + _DENIABLE
    + r"|\b(?:no|without|(?:not|don't|never) (?:use|using|have)) (?:a |an |any )?" + _EN_DENIABLE)
_NAMES_A_PERSON = re.compile(
    r"(?<!gap )(?<!can )(?<!muon )(?<!voi )\b(?:nguoi|nhan vien) (?:that|thiet)\b"
    r"|\b(?:real|actual) (?:person|people|human|humans)\b")


def check_wording(text) -> str:
    """G9: OK, MISSING (no AI idea) or DENIAL. Denial wins; empty means default, so OK."""
    cleaned = clean_text(text)
    if not cleaned:
        return OK
    folded = _fold(cleaned.replace(PLACEHOLDER, " , "))  # the shop's name cannot rescue it
    claims = _KIND_OF_BOT.sub(" , ", _NOT_A_PERSON.sub(" , ", folded))
    if _DENIES_AI.search(claims) or _TALKS_TO_A_PERSON.search(_CONDITION.sub(" , ", claims)):
        return DENIAL
    rest = _REFUSES_AI.sub(" , ", _KIND_OF_BOT.sub(" , ", folded))
    if _SAYS_AI.search(rest):
        return OK
    return DENIAL if rest != folded or _NAMES_A_PERSON.search(claims) else MISSING


def wording_reason(verdict: str, pick) -> str:
    """Sentence for the owner; `pick(vi, en)` belongs to the caller. Empty when fine."""
    return pick(*_REASON[verdict]) if verdict in _REASON else ""


def wording_check_response(text, pick) -> dict:
    """Body of POST /chatbots/ai-wording-check for the form field `text`."""
    verdict = check_wording(text)
    return {"ok": True, "valid": verdict == OK, "reason": wording_reason(verdict, pick)}


def usable_custom_text(value) -> str:
    """The cleaned sentence when it may be used, else empty (so the default applies)."""
    cleaned = clean_text(value)
    return cleaned if cleaned and check_wording(cleaned) == OK else ""


def text_problem(bot, pick) -> str:
    """`ai_disclosure_text_problem`: why a stored sentence is being ignored (H19)."""
    verdict = check_wording((bot or {}).get("ai_disclosure_text"))
    reasons = zip(_FALLBACK_NOTE, _REASON.get(verdict, ()))
    return pick(*map("".join, reasons)) if verdict in _REASON else ""


# ------------------------------------------------------------------ "told" marks

_LOCK = threading.RLock()  # reads too: Windows refuses to swap a file somebody has open
_UNSAVED: dict = {}  # path -> {key: time, or None when forgotten}: writes the disk refused


def _switched_off() -> bool:
    return os.environ.get(TEST_SWITCH) == "1"


def _key(channel, account, chat_id) -> str:
    return "|".join("" if part is None else str(part) for part in (channel, account, chat_id))


def _fresh(stamp, now) -> bool:
    """A usable mark is a plain number, not in the future, younger than the retention."""
    if type(stamp) not in (int, float):
        return False
    try:
        return 0 <= now - stamp < RETENTION_SECONDS
    except OverflowError:
        return False


def _load(path) -> tuple[dict, bool]:
    """Marks, and whether the file may be replaced. Missing or broken: nobody was told."""
    data, replaceable = {}, True
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (FileNotFoundError, ValueError, RecursionError):
        pass
    except OSError:  # there but held by another program: writing now would wipe every mark
        replaceable = False
    data = data if isinstance(data, dict) else {}
    data.update(_UNSAVED.get(path, {}))
    return data, replaceable


def _was_told(state_dir, key, now) -> bool:
    try:
        with _LOCK:
            return _fresh(_load(os.path.join(state_dir, SEEN_FILE))[0].get(key), now)
    except TypeError:  # no usable state directory
        return False


def _rewrite(state_dir, key, clock, forget=False) -> bool:
    """Set or drop one mark and purge stale ones, as one atomic file swap."""
    try:
        path = os.path.join(state_dir, SEEN_FILE)
    except TypeError:
        return False
    with _LOCK:
        data, replaceable = _load(path)
        if forget and data.get(key) is None:
            return False  # nothing to forget, so no write
        now = clock()  # read inside the lock: earlier writers are never "in the future"
        data[key] = None if forget else now
        unsaved = {**_UNSAVED.pop(path, {}), key: data[key]}
        temp = path + ".tmp"  # fixed name: the next write overwrites a leftover
        try:
            if not replaceable:
                raise PermissionError(path)
            os.makedirs(state_dir, exist_ok=True)
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump({k: v for k, v in data.items() if _fresh(v, now)}, handle,
                          separators=(",", ":"))
                handle.flush()
                try:
                    os.fsync(handle.fileno())
                except OSError:
                    pass  # some filesystems cannot sync; the swap is still atomic
            os.replace(temp, path)
            return True
        except (OSError, ValueError):  # the customer still gets the reply; the next write retries
            _UNSAVED[path] = {k: v for k, v in unsaved.items() if v is None or _fresh(v, now)}
            return False


def forget(state_dir, channel, account, chat_id, now=time.time) -> bool:
    """H24: drop the mark of one chat. True when a mark was removed."""
    return _rewrite(state_dir, _key(channel, account, chat_id), now, forget=True)


# -------------------------------------------------------------- notice and prompt

def _shop(bot) -> str:
    return _squash(bot.get("name")) or "shop"


def _language(bot, customer_text) -> str:
    pinned = str(bot.get("ngon_ngu") or "").strip().lower()
    return guess_language(customer_text) if pinned in ("", "auto") else pinned


def notice_text(bot, customer_text="", pick_lang=default_pick_lang) -> str:
    """The notice sentence for this bot and customer, without the link line."""
    bot = bot or {}
    custom = usable_custom_text(bot.get("ai_disclosure_text"))
    template = custom or pick_lang(NOTICE, _language(bot, customer_text))
    return template.replace(PLACEHOLDER, _shop(bot))


def prompt_addendum(bot) -> str:
    """H23: block to append AFTER the owner's instructions. Empty under the test switch."""
    if _switched_off():
        return ""
    bot = bot or {}
    block = _PROMPT.replace(PLACEHOLDER, _shop(bot)[:PROMPT_NAME_ROOM])
    link = clean_link(bot.get("privacy_link"))
    return block + (_PROMPT_LINK.replace("{link}", link) if link else "")


def _carries(reply, notice, line) -> bool:
    """H6: the notice stands as its own sentence, not just the same letters in a product answer."""
    lines = (_squash(row) for row in reply.splitlines())  # so that no pattern meets a long gap
    text = "\n".join(row for row in lines if row)
    words, tail = ("[ \n]".join(map(re.escape, part.split())) for part in (notice, line))
    ending = "" if notice.rstrip()[-1:] in (".", "!", "?") else (
        r"(?= ?(?:[.!\n]|$)" + (r"|[ \n]" + tail if tail else "") + ")")
    return bool(re.search(r"(?:^|\n|(?<=[.!?]) )" + words + ending, text))


def apply(reply, bot, customer_text="", channel="", account="", chat_id="", *,
          state_dir=None, separator="", delivered=True,
          pick_lang=default_pick_lang, now=time.time):
    """Return the reply with the notice and privacy link where they are due.

    separator: the caller's message divider on channels that send several short
    messages; empty on the others. delivered=False for drafts and held replies:
    the notice is shown but the chat is not marked as told.
    """
    if _switched_off() or not isinstance(reply, str) or not reply.strip():
        return reply
    bot = bot or {}
    key = _key(channel, account, chat_id)
    link = clean_link(bot.get("privacy_link"))
    line = ""
    if link:
        line = pick_lang(LINK_LINE, _language(bot, customer_text)).replace("{link}", link)
    out = reply
    asked = asks_if_human(customer_text)  # always answered, whatever the owner set
    if asked or (is_enabled(bot.get("ai_disclosure")) and not _was_told(state_dir, key, now())):
        notice = notice_text(bot, customer_text, pick_lang)
        if not _carries(reply, notice, line):  # an approved draft already carries it
            if line and link not in notice:
                notice += " " + line
            out = notice + ("\n" + separator + "\n" if separator else "\n\n") + reply
        if delivered:
            _rewrite(state_dir, key, now)
    if line and link not in out and asks_about_personal_data(customer_text):
        out = out.rstrip() + "\n\n" + line
    return out
