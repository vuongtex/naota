"""The sidebar's page and group ids, and the spoken words that lead to each of them.

Two different paths open a page by name, and once only one of them knew the aliases:
  - the main brain calls the `naota_ui` tool (system/plugins/naota-ui/plugin.py), which resolves
    the name;
  - the VOICE brain writes a `NAOTA_UI: open_page ...` line on its own, which main.py passes
    straight to the dashboard (the Voice V2 shortcut). That path used to forward the model's
    wording as is, so "công cụ" or "kỹ năng" instead of the English id got "page does not exist".
Keeping the tables here gives both paths the same answer.

The sidebar labels are Vietnamese (Trợ lý, Kỹ năng, Quy trình, Công cụ), so the aliases have to
cover EXACTLY what people see and say: reading "Công cụ" and saying "mở trang công cụ" must reach
the plugins page.

The data tables keep double quotes and one-pair-per-entry layout deliberately, because the
dashboard tests read this file as text and search for those exact pairs.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

# fmt: off
# Valid pages = RAIL_ITEMS in dashboard/console.js and PAGES in dashboard/ui-actions.js, in that
# order. A new page goes into all three.
PAGES = (
    "home", "chat", "settings", "workspace", "teams", "skills",
    "chatbots", "conversations", "files", "terminal", "coding", "browser",
    "tasks", "webhooks", "learn", "office", "models", "channels", "mcp",
    "plugins", "packs", "logs", "account", "usage", "logins", "pet", "share",
)

# Words people say, mapped to a page id. Lookups fold text to plain ASCII first, so every key is
# written WITHOUT Vietnamese marks. Every Vietnamese label shown on the sidebar must be here.
# Grouped by the page they open.
ALIASES = {
    # Kanban and Scheduled merged into the Tasks page ("Nhiệm vụ"); their old ids stay as words.
    "viec": "tasks", "cong viec": "tasks", "bang viec": "tasks", "task": "tasks",
    "tasks": "tasks", "nhiem vu": "tasks", "kanban": "tasks", "selfimprove": "tasks",
    "lap lai": "tasks", "thoi quen": "tasks", "tu hoc": "tasks", "self improve": "tasks",
    "viec dinh ky": "tasks", "nhac hen": "tasks", "scheduled": "tasks",
    "tep": "files", "tep tin": "files", "file": "files", "thu muc": "files",
    "brain": "files", "tai lieu": "files",
    "cai dat": "settings", "setting": "settings", "thiet lap": "settings",
    "mo hinh": "models", "model": "models", "bo nao": "models", "engine": "models",
    "models ai": "models",
    "ket noi": "mcp", "ket noi du lieu": "mcp", "connections": "mcp", "nguon": "mcp", "connect": "mcp", "nguon du lieu": "mcp",
    "goi": "packs", "kho": "packs", "store": "packs", "pack": "packs",
    "naota store": "packs", "cho ung dung": "packs",
    "kenh": "channels", "telegram": "channels", "zalo": "channels",
    "kenh cua toi": "channels",
    # "muc dung" is looked up before the lead-in "muc" is taken off (see _KEPT_WHOLE).
    "muc dung": "usage", "token": "usage", "chi phi": "usage",
    # A bare "hoi thoai" stays the chat page (people are used to it); the customer inbox needs
    # "khách" or "hộp thư" in the phrase (see conversations below).
    "tro chuyen": "chat", "hoi thoai": "chat",
    "trang chu": "home", "naota": "home", "do thi": "home", "graph": "home",
    "khoang nao": "home", "do thi tri thuc": "home", "so do": "home",
    "ban do bo nao": "home", "brain map": "home",
    "avatar": "pet", "linh vat": "pet", "mascot": "pet", "con pet": "pet", "pet": "pet", "thu cung": "pet",
    "chia se": "share", "share": "share", "link chia se": "share", "duong link": "share",
    "shared links": "share", "quan ly chia se": "share",
    "hoc": "learn", "ghi nho": "learn", "memory": "learn",
    "webhook": "webhooks", "webhooks": "webhooks", "hook": "webhooks",
    "tich hop": "webhooks", "integration": "webhooks", "integrations": "webhooks",
    "token api": "webhooks", "api token": "webhooks", "api": "webhooks",
    "van phong": "office", "office": "office", "phong ban": "office", "nhan su so": "office",
    "kho dang nhap": "logins", "dang nhap": "logins", "cookie": "logins", "cookies": "logins",
    "logins": "logins", "login vault": "logins", "tai khoan dang nhap": "logins",
    "phien dang nhap": "logins",
    "trinh duyet": "browser", "browser": "browser", "chrome": "browser",
    "chromium": "browser", "duyet web": "browser", "luot web": "browser",
    # A bare "code" KEEPS its old meaning, Terminal: people typed it daily long before the coding
    # page existed, and moving a word in use takes it away from them.
    "code": "terminal", "ma": "terminal",
    "coding": "coding", "lap trinh": "coding", "sua code": "coding", "repo": "coding",
    "nhat ky": "logs", "log": "logs", "cap nhat": "logs", "phien ban": "logs",
    "updates": "logs", "changelog": "logs",
    "tai khoan": "account",
    # Assistants and Workflows merged into one page (Cộng sự); the earlier labels and the old
    # plural ids ("agents", "workflows") from older prompts and bookmarks still open it.
    "quy trinh": "workspace", "workflow": "workspace", "agent": "workspace",
    "tro ly": "workspace", "assistants": "workspace", "tro ly rieng": "workspace", "vai": "workspace",
    "cong su": "workspace", "workspace": "workspace", "tro ly va quy trinh": "workspace",
    "agents": "workspace", "workflows": "workspace",
    "ky nang": "skills", "skill": "skills",
    "chatbot": "chatbots", "bot": "chatbots", "bot tra loi khach": "chatbots",
    "tra loi khach": "chatbots", "tao chatbot": "chatbots",
    "cong cu": "plugins", "plugin": "plugins", "tien ich": "plugins",
    # The customer inbox (Chatbot V2). The sidebar calls the page "Chatbot" with tabs Hòm thư bot
    # / Kênh của bot (formerly Tài khoản bot, kept so familiar commands still work) / Tạo chatbot.
    "hoi thoai khach": "conversations", "hop thu khach": "conversations",
    "tin nhan khach": "conversations", "conversations": "conversations",
    "inbox khach": "conversations", "hop thu hoi thoai": "conversations",
    "khach nhan": "conversations",
    "hom thu bot": "conversations", "tai khoan bot": "conversations",
    "kenh cua bot": "conversations", "kenh bot": "conversations",
    # The team chat page, "Nhóm" on the sidebar. A bare "nhom" is NOT here (see _WHOLE_PHRASE).
    "nhom chat": "teams", "team": "teams", "teams": "teams",
}

# Sidebar groups = RAIL_GROUPS in dashboard/console.js (`id` keys) and GROUPS in
# dashboard/ui-actions.js. Opening a GROUP is not opening a PAGE: people often want to unfold a
# collapsed section to see what is inside before picking anything.
GROUPS = ("bo_nao", "nang_luc", "viec", "ket_noi", "nang_cao", "he_thong")

GROUP_ALIASES = {
    # The "Trợ lý" group was folded into Bộ não; its old words point there so spoken commands
    # keep working.
    "tro ly": "bo_nao", "assistant": "bo_nao", "bo nao": "bo_nao",
    "second brain": "bo_nao", "brain": "bo_nao",
    # The "Code" group left the rail and Terminal moved to Advanced, so those words open
    # Advanced instead of failing.
    "code": "nang_cao", "lap trinh": "nang_cao", "nang cao": "nang_cao",
    "advanced": "nang_cao", "mo rong": "nang_cao",
    "nang luc": "nang_luc", "kha nang": "nang_luc", "capability": "nang_luc",
    "capabilities": "nang_luc",
    "doi ngu": "nang_luc",
    "viec": "viec", "cong viec": "viec", "task": "viec", "work": "viec",
    "ket noi": "ket_noi", "connect": "ket_noi", "connections": "ket_noi", "ket noi va model": "ket_noi",
    "he thong": "he_thong", "system": "he_thong", "cai dat chung": "he_thong",
}

# Scroll scopes. "cuộn xuống" must scroll WHAT THE PERSON IS LOOKING AT; the command once always
# scrolled the chat, so on the Learning or Scheduled page the list stood still while the chat
# beside it jumped (BUG-001). The target now carries a scope:
#   top | bottom              - automatic: the open content page if there is one, else the chat
#   page_top | page_bottom    - force the content of the open page
#   chat_top | chat_bottom    - force the conversation pane
SCROLL_TARGETS = ("top", "bottom", "page_top", "page_bottom", "chat_top", "chat_bottom")
# fmt: on

# An alias that only counts when it is the ENTIRE phrase left after the lead-in words are gone,
# never as a piece of a longer phrase. Finding "nhom" inside a phrase would swallow every sentence
# about a sidebar group ("nhóm việc" -> Tasks, "nhóm code" -> Code) and break commands people use.
_WHOLE_PHRASE = {'nhom': 'teams'}

# A page name that itself begins with a lead-in word. Taking "muc" off "Mức dùng" leaves "dung", and
# an alias that short would also match "ứng dụng", "nội dung", "người dùng" and "dừng".
_KEPT_WHOLE = frozenset({'muc dung'})


@dataclass(frozen=True)
class _Vocabulary:
    """Everything needed to turn a spoken phrase into one kind of id (a page or a group)."""

    lead_ins: tuple  # words people put first ("mở", "trang"...), removed over and over
    aliases: dict
    valid: tuple


# Lead-ins are stripped REPEATEDLY: "mở trang kỹ năng" has two of them, and removing only one left
# "trang ky nang", which no two-word alias could match (an old bug).
_PAGE_WORDS_IN = _Vocabulary(
    lead_ins=tuple(f'{word} ' for word in ('trang', 'page', 'mo', 'open', 'muc', 'tab', 'cho xem',
                                           'xem', 'vao')),
    aliases=ALIASES,
    valid=PAGES,
)
_GROUP_WORDS_IN = _Vocabulary(
    lead_ins=tuple(f'{word} ' for word in ('nhom', 'group', 'muc', 'phan', 'mo', 'open', 'bung',
                                           'cho xem', 'xem')),
    aliases=GROUP_ALIASES,
    valid=GROUPS,
)


def _words(text: str) -> frozenset:
    return frozenset(text.split())


# Scroll vocabulary. Anything outside it ("scroll left", "50%") is refused rather than quietly
# read as "bottom".
_TOWARD_TOP = _words('top len dau tren up cung')
_TOWARD_BOTTOM = _words('bottom xuong cuoi duoi down het')
_SCROLL_ALLOWED = (
    _TOWARD_TOP
    | _TOWARD_BOTTOM
    | _words('chat hoi thoai tro chuyen tin nhan')
    | _words('page trang noi dung man hinh danh sach bang cua so pane khung list')
    | _words(
        'cuon scroll keo cai nay do dang xem giup ho minh em anh chi ban di ve toi o cho phan '
        'muc luon chut ti mot chuc mai tiep them nua va roi'
    )
)
# Scope is decided by PHRASES, not single words: "khung chat" and "khung nội dung" both contain
# "khung", so a word-by-word guess would be wrong straight away. Chat is checked before page.
_SCOPE_PHRASES = (
    ('chat', ('chat', 'hoi thoai', 'tro chuyen', 'tin nhan', 'cuoc noi chuyen')),
    ('page', ('trang', 'page', 'noi dung', 'man hinh', 'danh sach', 'cua so', 'pane', 'bang',
              'list')),
)
_SIDEBAR_CLOSE = frozenset({'close', 'dong', 'thu', 'thu gon', 'gap'})


def khong_dau(s: str) -> str:
    """Fold text to lowercase ASCII words: accents dropped (đ becomes d), punctuation to spaces."""
    text = unicodedata.normalize('NFKD', str(s or '').strip().lower().replace('đ', 'd'))
    out = []
    for char in text:
        if unicodedata.combining(char):
            continue
        out.append(char if char.isalnum() or char.isspace() else ' ')
    return ' '.join(''.join(out).split())


def _without_lead_ins(text: str, lead_ins: tuple) -> str:
    """Peel lead-in words off the front until none of them is left."""
    stripped = True
    while stripped and text not in _KEPT_WHOLE:
        stripped = False
        for lead in lead_ins:
            if text.startswith(lead):
                text = text[len(lead):].strip()
                stripped = True
                break
    return text


def _candidates(phrase: str):
    """The phrase itself, then every shorter run of its words: longest first, left to right."""
    yield phrase
    words = phrase.split()
    for length in range(len(words) - 1, 0, -1):
        for first in range(len(words) - length + 1):
            yield ' '.join(words[first:first + length])


def _match(phrase: str, vocab: _Vocabulary) -> str:
    """The first candidate that is a valid id or a known alias ("trang viec kanban" -> "kanban")."""
    for candidate in _candidates(phrase):
        if candidate in vocab.valid:
            return candidate
        hit = vocab.aliases.get(candidate)
        if hit is not None:
            return hit
    return ''


def resolve_page(target: str) -> str:
    """The page id the phrase names, or ""."""
    phrase = _without_lead_ins(khong_dau(target), _PAGE_WORDS_IN.lead_ins)
    if phrase in _WHOLE_PHRASE:
        return _WHOLE_PHRASE[phrase]
    return _match(phrase, _PAGE_WORDS_IN)


def resolve_group(target: str) -> str:
    """The sidebar group id the phrase names, or ""."""
    phrase = _without_lead_ins(khong_dau(target), _GROUP_WORDS_IN.lead_ins)
    underscored = phrase.replace(' ', '_')
    return underscored if underscored in GROUPS else _match(phrase, _GROUP_WORDS_IN)


def scroll_hop_le(target: str) -> bool:
    """True only for phrases made entirely of scrolling words. Anything else (left, right, 50%)
    is turned down here on the server."""
    words = khong_dau(target).split()
    return bool(words) and _SCROLL_ALLOWED.issuperset(words)


def resolve_scroll(target: str) -> str:
    """One of SCROLL_TARGETS, or "" when the phrase is not about scrolling."""
    phrase = khong_dau(target)
    if not scroll_hop_le(phrase):
        return ''
    words = set(phrase.split())
    goes_up = bool(words & _TOWARD_TOP) and not (words & _TOWARD_BOTTOM)
    edge = 'top' if goes_up else 'bottom'
    for scope, phrases in _SCOPE_PHRASES:
        if any(part in phrase for part in phrases):
            return f'{scope}_{edge}'
    return edge


def _sidebar_state(raw: str) -> str:
    return 'close' if khong_dau(raw) in _SIDEBAR_CLOSE else 'open'


def _file_path(raw: str) -> str:
    return raw.replace('\\', '/').lstrip('./')


_NORMALISERS = {
    'open_page': resolve_page,
    'open_group': resolve_group,
    'scroll': resolve_scroll,
    'open_file': _file_path,
    'sidebar': _sidebar_state,
}


def normalize_target(action: str, target: str) -> str:
    """Rewrite ``target`` into the canonical form the dashboard takes (ui-actions.js accepts
    canonical ids only). Actions without a rule pass the trimmed target through."""
    raw = str(target or '').strip()
    rule = _NORMALISERS.get(action)
    return rule(raw) if rule is not None else raw
