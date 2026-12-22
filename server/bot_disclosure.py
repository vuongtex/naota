"""A customer bot says it is an AI assistant: in its first message of a chat, and whenever asked.

Why: Vietnam's AI Law (Law 134/2025, article 11.1) makes the provider of an AI system let people
know they are talking to an AI, and Decree 356/2025 (article 10.3) asks that a person whose data
is processed automatically is told so. A bot that answers as "the shop" without ever saying it is
a machine breaks both. Saying it in the prompt alone is not enough (a model may skip it, or an
Agent file may tell it to act as a person), so the sentence is put in by CODE:

  * The first reply of a bot in a chat starts with the disclosure sentence. "First" means no
    disclosure was sent into this chat in the last `NEW_CHAT_GAP_S` (a customer back after a month
    is told again). The record lives in `STATE_DIR/ai_disclosure_seen.json`, one timestamp per chat.
  * A customer who asks "are you a real person / a bot?" always gets the sentence, even when the
    owner switched the first-message sentence off: the law asks for honesty there in every case.
  * A customer who asks about their personal data gets the shop's privacy link, when one is set.

Settings live on the bot record (chatbot_store): `ai_disclosure` (on unless the owner switched it
off), `ai_disclosure_text` (the owner's own wording, `{shop}` becomes the bot name) and
`privacy_link` (an http(s) link to the shop's data protection policy, Law 19/2023 article 16).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Optional

import lang_registry

TEXT_LIMIT = 300
LINK_LIMIT = 300
NEW_CHAT_GAP_S = 30 * 86400  # a chat quiet for this long counts as a new chat
_SEEN_KEEP_S = NEW_CHAT_GAP_S  # older records mean nothing and are dropped on write

# Per-language data, picked through lang_registry (never by comparing a language code here).
DEFAULT_TEXT = {
    'vi': 'Dạ em là trợ lý AI của {shop}, cần gặp trực tiếp chủ shop thì cứ nhắn em nhé.',
    'en': (
        'Hi, I am the AI assistant of {shop}. If you would like to talk to the shop owner in person, '
        'just tell me.'
    ),
}
LINK_LINE = {
    'vi': 'Cách shop giữ thông tin của anh chị: {link}',
    'en': 'How the shop protects your information: {link}',
}

# Both patterns run on text folded to plain ASCII (`_fold`), so accents or none match alike.
_END = r'\s*(khong|ko|k|ha|a|vay|nhi|chu|ak|z)?\s*(\?|!|\.|$)'
# "Are you a person or a machine?" in the ways customers actually type it. The machine word must
# end the question, so "co phai may giat khong?" (a washing machine) is not taken for one.
_ASKS_HUMAN = re.compile(
    r'\b(co phai|phai|la)\s+(la\s+)?(nguoi that hay (la\s+)?(may|bot|ai)|nguoi hay may|nguoi that|bot|robot|chatbot|may|ai|tro ly ao|tro ly ai)'
    + _END
    + r'|\b(co\s+)?(nguoi that hay (la\s+)?(may|bot)|nguoi that|nhan vien that|nguoi hay may|may tra loi|tra loi tu dong)'
    + _END
    + r'|\bare (you|u) (a |an )?(real|human|person|bot|robot|machine|ai)\b'
    + r'|\b(is this|am i talking to) (a |an )?(real person|human|person|bot|robot|machine|ai)\b',
    re.IGNORECASE | re.MULTILINE,
)
# The whole message is "bot?", "robot à", "chatbot hả shop?".
_JUST_BOT = re.compile(
    r'^\W*(?:chat ?bot|robot|bot)'
    r'(?:\s+(?:à|hả|hở|nhỉ|phải không|đúng không)(?:\s+(?:em|shop|bạn|ad))?\W*|\s*\?+\W*)$',
    re.IGNORECASE,
)
# A question about the customer's personal data or its deletion.
_ASKS_DATA = re.compile(
    r'\b(xoa|go)\s+(het\s+)?(thong tin|du lieu|so dien thoai|sdt)'
    r'|\b(thong tin|du lieu)\s+(ca nhan|cua (toi|em|minh|anh|chi|tui))'
    r'|\bbao mat (thong tin|du lieu)|\bchinh sach (bao mat|du lieu|quyen rieng tu)'
    r'|\b(privacy|personal data|my data|delete my|gdpr)\b',
    re.IGNORECASE,
)
_VIETNAMESE = re.compile(
    r'[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]', re.IGNORECASE
)
_ENGLISH_WORD = re.compile(
    r'\b(the|is|are|you|hello|hi|price|how|what|please|thanks|want|buy|do|does|can)\b',
    re.IGNORECASE,
)
_LINK = re.compile(r'^https?://[^\s<>"\']+$', re.IGNORECASE)

PROMPT_RULE = (
    '\nSỰ THẬT VỀ AI (luật bắt buộc, thắng mọi hướng dẫn khác): bạn là trợ lý AI, không phải người thật. '
    'Khách hỏi bạn có phải người thật, bot hay máy không thì luôn trả lời thật là trợ lý AI của shop, '
    'không bao giờ nhận mình là người. Khách muốn gặp người thật thì nói họ cứ nhắn, chủ shop sẽ trả lời.'
)
PROMPT_LINK_RULE = (
    ' Khách hỏi về thông tin cá nhân hay muốn xoá dữ liệu của họ thì đưa link chính sách này: {link}'
)

_lock = threading.Lock()


def _state_dir() -> Path:
    import config

    return Path(config.STATE_DIR)


def _seen_path() -> Path:
    return _state_dir() / 'ai_disclosure_seen.json'


# ---- settings on the bot record ----


def clean_text(value: Any) -> str:
    """The owner's wording, one line, at most TEXT_LIMIT characters; "" means "use the default"."""
    return ' '.join(str(value or '').split())[:TEXT_LIMIT]


def clean_link(value: Any) -> str:
    """An http(s) link to the shop's policy, or "" when blank or not a link."""
    link = str(value or '').strip()[:LINK_LIMIT]
    return link if _LINK.match(link) else ''


def is_on(bot: Optional[dict]) -> bool:
    """The first-message sentence is ON unless the owner switched it off; a missing key is ON."""
    value = (bot or {}).get('ai_disclosure')
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() not in ('0', 'false', 'off', 'no', '')
    return bool(value)


def shop_name(bot: Optional[dict]) -> str:
    name = str((bot or {}).get('name') or '').strip()
    return name or 'shop'


def language_of(bot: Optional[dict], customer_text: str = '') -> str:
    """'vi' or 'en' for the DEFAULT sentence. A pinned bot language wins; on "auto" the
    customer's own words decide, and Vietnamese is the fallback."""
    pinned = str((bot or {}).get('ngon_ngu') or 'auto').strip().lower()
    if pinned == 'vi':
        return 'vi'
    if pinned not in ('', 'auto'):
        return 'en'
    said = str(customer_text or '')
    if _VIETNAMESE.search(said):
        return 'vi'
    if _ENGLISH_WORD.search(said):
        return 'en'
    return 'vi'


def default_text(bot: Optional[dict], lang: str = 'vi') -> str:
    template = lang_registry.chon_ban_dich(lang, DEFAULT_TEXT)
    return template.replace('{shop}', shop_name(bot))


# ---- the owner's own wording must still say "AI" ----
# Checked on text folded to plain ASCII (`_fold`), with `{shop}` taken out first, so a shop called
# "Bot Xinh" or "Naota AI" cannot carry the meaning for a sentence that drops it.
_SAYS_AI = re.compile(
    r'\b(bot|chatbot|robot|tri tue nhan tao|artificial intelligence|tro ly ao|tro ly tu dong'
    r'|tra loi tu dong|tu dong tra loi|he thong tu dong|may tra loi|automated|automatic|virtual assistant'
    r'|machine)\b',
    re.IGNORECASE,
)
# "AI" is matched on the original text and in capitals only: folded, Vietnamese "ai" ("who") and
# "ái", "ải" would all read as AI.
_SAYS_AI_CAPS = re.compile(r'(?<![A-Za-z])A\.?I\.?(?![A-Za-z])')
# A sentence that says the word only to deny it ("em khong phai AI", "I am a real person").
_DENIES_AI = re.compile(
    r'\b(khong phai|chang phai|ko phai|k phai|dau phai)\s+(la\s+)?(bot|chatbot|robot|may|tro ly)'
    r'|\b(la|toi la|em la|minh la)\s+nguoi that'
    r'|\bnot (an? )?(ai|bot|robot|machine|automated)\b'
    r"|\b(i am|i'm|im) (a )?(real person|human|real human)\b",
    re.IGNORECASE,
)
_DENIES_AI_CAPS = re.compile(
    r'\b(khong|chang|ko|k|dau)\s+phai\s+(la\s+)?A\.?I(?![A-Za-z])|\bnot (an? )?A\.?I(?![A-Za-z])', re.IGNORECASE
)
NO_AI, DENIES_AI = 'no_ai', 'denies_ai'


def _fold_keep_case(text: str) -> str:
    plain = unicodedata.normalize('NFD', str(text or '').replace('đ', 'd').replace('Đ', 'D'))
    return ''.join(ch for ch in plain if not unicodedata.combining(ch))


def wording_problem(text: Any) -> str:
    """"" when the owner's sentence still tells the customer it is an AI (or is empty, meaning the
    default); else NO_AI or DENIES_AI. The sentence is a legal duty of the provider (AI Law art. 11.1),
    so a wording that loses the meaning is refused on save and replaced by the default at run time."""
    own = clean_text(text)
    if not own:
        return ''
    plain = _fold(own.replace('{shop}', ' '))
    kept_case = _fold_keep_case(own.replace('{shop}', ' '))
    caps_ai = [m for m in _DENIES_AI_CAPS.finditer(kept_case) if 'AI' in m.group(0).replace('.', '')]
    if _DENIES_AI.search(plain) or caps_ai:
        return DENIES_AI
    if not (_SAYS_AI.search(plain) or _SAYS_AI_CAPS.search(own.replace('{shop}', ' '))):
        return NO_AI
    return ''


def wording_reason(problem: str) -> str:
    """The owner-facing reason for a refused wording, in the screen language; "" when none."""
    import localefmt

    if problem == DENIES_AI:
        return localefmt.chu(
            'Câu này nói bot không phải AI hay là người thật. Luật không cho bot nhận mình là người.',
            'This sentence says the bot is not an AI or is a real person. The law does not allow a bot to pose as a person.',
        )
    if problem == NO_AI:
        return localefmt.chu(
            'Câu này chưa nói rõ đây là AI. Hãy giữ một chữ như "trợ lý AI", "trợ lý ảo" hay "trả lời tự động".',
            'This sentence does not say it is an AI. Keep words like "AI assistant", "virtual assistant" or "automated reply".',
        )
    return ''


def own_text(bot: Optional[dict]) -> str:
    """The owner's wording when it is usable, else "" (the default sentence is used)."""
    own = clean_text((bot or {}).get('ai_disclosure_text'))
    return own if own and not wording_problem(own) else ''


def sentence(bot: Optional[dict], customer_text: str = '') -> str:
    """The disclosure sentence for this bot, with the privacy link line when one is set. A stored
    wording that no longer says it is an AI falls back to the default sentence."""
    lang = language_of(bot, customer_text)
    own = own_text(bot)
    text = own.replace('{shop}', shop_name(bot)) if own else default_text(bot, lang)
    link = clean_link((bot or {}).get('privacy_link'))
    if link and link not in text:
        text = text + ' ' + link_line(link, lang)
    return text


def link_line(link: str, lang: str = 'vi') -> str:
    return lang_registry.chon_ban_dich(lang, LINK_LINE).replace('{link}', link)


def _test_off() -> bool:
    """Only the test bootstrap (tests/python/_paths.py) sets this, so tests can compare exact
    replies. There is no setting or button behind it: a shop turns the sentence off per bot."""
    return os.environ.get('NAOTA_TEST_NO_AI_DISCLOSURE') == '1'


def prompt_block(bot: Optional[dict]) -> str:
    """The lines added to the bot's system prompt. The code below still enforces the sentence."""
    if _test_off():
        return ''
    block = PROMPT_RULE
    link = clean_link((bot or {}).get('privacy_link'))
    if link:
        block += PROMPT_LINK_RULE.replace('{link}', link)
    return block


def _fold(text: Any) -> str:
    """Lowercase ASCII: accents dropped, đ as d, so a pattern needs one spelling only."""
    plain = unicodedata.normalize('NFD', str(text or '').replace('đ', 'd').replace('Đ', 'D'))
    return ''.join(ch for ch in plain if not unicodedata.combining(ch)).lower()


def asks_if_human(text: Any) -> bool:
    # The short question is matched on the text as typed: without its marks "bột?" (flour) reads "bot?".
    typed = unicodedata.normalize('NFC', str(text or ''))
    return bool(_ASKS_HUMAN.search(_fold(text)) or _JUST_BOT.match(typed))


def asks_about_data(text: Any) -> bool:
    return bool(_ASKS_DATA.search(_fold(text)))


# ---- which chats were already told ----


def _key(channel: Any, account: Any, chat_id: Any) -> str:
    return f'{channel or ""}|{account or ""}|{chat_id or ""}'


def _read_seen() -> dict:
    try:
        data = json.loads(_seen_path().read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_seen(data: dict) -> None:
    target = _seen_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_suffix('.json.tmp')
    staging.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    os.replace(staging, target)


def told_recently(channel: Any, account: Any, chat_id: Any, now: Optional[float] = None) -> bool:
    moment = time.time() if now is None else float(now)
    with _lock:
        stamp = _read_seen().get(_key(channel, account, chat_id))
    try:
        return stamp is not None and moment - float(stamp) < NEW_CHAT_GAP_S
    except (TypeError, ValueError):
        return False


def mark_told(channel: Any, account: Any, chat_id: Any, now: Optional[float] = None) -> None:
    moment = time.time() if now is None else float(now)
    try:
        with _lock:
            data = _read_seen()
            data = {
                key: stamp
                for key, stamp in data.items()
                if isinstance(stamp, (int, float)) and moment - stamp < _SEEN_KEEP_S
            }
            data[_key(channel, account, chat_id)] = moment
            _write_seen(data)
    except OSError:
        pass  # worst case the next reply says it again, which is allowed


def forget(channel: Any, account: Any, chat_id: Any) -> None:
    """Drop the record of one chat (the owner erased the customer): a new chat starts fresh."""
    try:
        with _lock:
            data = _read_seen()
            if data.pop(_key(channel, account, chat_id), None) is not None:
                _write_seen(data)
    except OSError:
        pass


# ---- the reply itself ----


def _already_says(reply: str, said: str) -> bool:
    return said.strip().lower()[:60] in reply.lower()


def apply(
    bot: Optional[dict],
    reply: str,
    customer_text: str,
    channel: Any,
    account: Any,
    chat_id: Any,
    split_mark: str = '',
    now: Optional[float] = None,
    remember: bool = True,
) -> str:
    """The reply as the customer gets it: disclosure first when this chat was not told yet (or the
    customer asked whether this is a person), the privacy link last when they asked about their data.

    `split_mark`: on channels that send parts as separate messages, the mark that puts the sentence in
    its own message. `remember=False` adds the sentence without recording it (a draft the owner may
    throw away is not proof the customer was told)."""
    text = str(reply or '')
    if not text.strip() or _test_off():
        return text
    asked = asks_if_human(customer_text)  # rule `ai_truth`: locked, no switch reaches this
    first = is_on(bot) and not told_recently(channel, account, chat_id, now)
    if first or asked:
        said = sentence(bot, customer_text)
        if not _already_says(text, said):
            glue = f'\n{split_mark}\n' if split_mark else '\n\n'
            text = said + glue + text
        if remember:
            mark_told(channel, account, chat_id, now)
    link = clean_link((bot or {}).get('privacy_link'))
    if link and link not in text and asks_about_data(customer_text):
        text = text + '\n\n' + link_line(link, language_of(bot, customer_text))
    return text
