"""One sentence in the main chat for several assistants: "Gửi cho Mai và Lan: hôm nay bán được gì?"

The main brain has no tool that talks to an assistant, so such a sentence used to end in one brain
answering for everybody. It is read here instead, without a model: when EVERY name before the colon
is an assistant of the brain, each one gets the words after the colon in its own chat, and its
answer comes back to the chat the sentence was typed in (the "/" command's route, `origin_chat`).

A short name is enough ("Mai" for "Trợ lý Mai bán hàng"). A name that fits two assistants is asked
about and nothing is sent. A name that is no assistant at all (a Zalo contact, a customer) leaves
the sentence to the brain, exactly as before; so does a sentence with a single name, because
"Gửi cho Mai: ..." is how the owner asks for a Zalo message.
"""

from __future__ import annotations

import json
import re
import unicodedata

import localefmt

MAX_NAMES_CHARS = 200
# The words may follow the blocks the page puts in front (attached files, the open file, the page).
_HEAD = re.compile(
    r'(?:\A|(?<=\]\n\n))\s*'
    r'(?:(?:hãy|nhờ|em|please)\s+)?'
    r'(?:gửi|gởi|nhắn|hỏi|giao|bảo|chuyển|send|tell|ask|message)\s+'
    r'(?:(?:tin nhắn|tin|câu hỏi|câu này|việc này|việc|this)\s+)?'
    r'(?:(?:cho|tới|đến|to)\s+)?'
    r'(?P<names>[^:\n]{3,%d}?)\s*:\s*(?P<body>\S.*)\Z' % MAX_NAMES_CHARS,
    re.IGNORECASE | re.DOTALL,
)
_JOINERS = re.compile(r'(\s*[,&+]\s*(?:và\s+|and\s+)?|\s+(?:và|and|với)\s+)', re.IGNORECASE)
_TITLES = re.compile(r'^(?:các |hai |ba )?(?:trợ lý|assistants?|bạn|em|agents?)\s+', re.IGNORECASE)


def _plain(text) -> str:
    decomposed = unicodedata.normalize('NFD', str(text or '').lower().replace('đ', 'd'))
    return ''.join(ch for ch in decomposed if not unicodedata.combining(ch))


def _words(text, fold) -> list:
    return re.findall(r'[^\W_]+', fold(text))


def _exact_case(text) -> str:
    return unicodedata.normalize('NFC', str(text or '')).lower()


def _inside(part: list, whole: list) -> bool:
    size = len(part)
    return any(whole[at:at + size] == part for at in range(len(whole) - size + 1))


def find(name: str, agents: list) -> list:
    """The assistants a typed name can mean. The first rule that finds any decides: the whole name
    or slug, then part of the name with its accents, then the same without accents."""
    typed = _TITLES.sub('', str(name or '').strip().lstrip('@').strip())
    for fold in (_exact_case, _plain):
        words = _words(typed, fold)
        if not words:
            return []
        same = [a for a in agents
                if words in (_words(a.get('name'), fold), _words(a.get('slug'), fold))]
        if same:
            return same
        part = [a for a in agents if _inside(words, _words(a.get('name'), fold))]
        if part:
            return part
    return []


def _split_names(text: str, agents: list) -> list | None:
    """[(typed name, assistants it fits)], or None when some name is no assistant. The longest run
    is tried first, so an assistant called "Content và quảng cáo" stays one name."""
    pieces = _JOINERS.split(text)
    found, at = [], 0
    while at < len(pieces):
        for end in range(len(pieces), at, -2):
            typed = ''.join(pieces[at:end]).strip()
            hits = find(typed, agents)
            if hits:
                found.append((typed, hits))
                at = end + 1
                break
        else:
            return None
    return found


def read(message: str, agents: list) -> dict | None:
    """What the sentence asks for, or None when the main brain should have it.

    {'to': [assistants], 'text': the words for them (with any file blocks), 'unclear': [(typed
    name, assistants it fits)]}; `to` is only complete when `unclear` is empty."""
    whole = str(message or '')
    head = _HEAD.search(whole)
    if not head or not agents:
        return None
    named = _split_names(head['names'], agents)
    if not named:
        return None
    unclear = [(typed, hits) for typed, hits in named if len(hits) > 1]
    to = {hits[0]['slug']: hits[0] for _typed, hits in named if len(hits) == 1}
    if len(to) + len(unclear) < 2:
        return None
    return {'to': list(to.values()), 'text': whole[:head.start()] + head['body'].strip(),
            'unclear': unclear}


def _name(agent: dict) -> str:
    return str(agent.get('name') or agent.get('slug') or '')


def question(unclear: list) -> str:
    lines = []
    for typed, hits in unclear:
        names = ', '.join(_name(a) for a in hits)
        lines.append(localefmt.chu(f'Tên "{typed}" trùng nhiều trợ lý: {names}.',
                                   f'"{typed}" fits more than one assistant: {names}.'))
    return ' '.join(lines) + ' ' + localefmt.chu('Bạn ghi rõ tên rồi gửi lại nhé, chưa gửi cho ai cả.',
                                                 'Write the full name and send again, nothing was sent.')


def receipt(sent: list, failed: list) -> str:
    parts = []
    if sent:
        names = ', '.join(f'**{_name(a)}**' for a in sent)
        parts.append(localefmt.chu(f'Đã gửi cho {names}. Ai trả lời xong thì câu trả lời hiện ở đây.',
                                   f'Sent to {names}. Each answer appears here when it is ready.'))
    if failed:
        names = ', '.join(f'**{_name(a)}**' for a in failed)
        parts.append(localefmt.chu(f'Chưa gửi được cho {names}, bạn thử lại giúp mình.',
                                   f'Could not send to {names}, please try again.'))
    return ' '.join(parts)


class _OneMessage:
    """A page that says one thing and leaves: the message takes the road of a typed one."""

    def __init__(self, frame: dict):
        self.cookies: dict = {}
        self.refused = False
        self._frame = json.dumps(frame, ensure_ascii=False)
        self._sid = frame['session_id']

    async def close(self, code: int = 1000):
        """No one is on the other end."""

    async def receive_text(self) -> str:
        frame, self._frame = self._frame, None
        if frame is None:
            from starlette.websockets import WebSocketDisconnect

            raise WebSocketDisconnect()
        return frame

    async def send_text(self, raw: str):
        event = json.loads(raw)
        if event.get('type') == 'error' and event.get('session_id') == self._sid:
            self.refused = True


def _chat_of(store, agent: dict, brain_key, brain_keys, busy) -> str:
    """The assistant's latest chat, so it still knows what was said; a new one when there is none
    or it is in the middle of an answer."""
    channel = f"agent:{agent['slug']}"
    for row in store.list_sessions(limit=1, brain=brain_keys, channel=channel):
        if not busy(row['id']):
            return row['id']
    return store.create_session(brain=brain_key, channel=channel)


async def deliver(order: dict, *, store, brain, brain_key, brain_keys, busy, origin: str, chat) -> str:
    """Send, and return the sentence for the chat it was typed in. `chat` is `_chat_socket`."""
    if order['unclear']:
        return question(order['unclear'])
    sent, failed = [], []
    for agent in order['to']:
        try:
            sid = _chat_of(store, agent, brain_key, brain_keys, busy)
            page = _OneMessage({'message': order['text'], 'brain': brain, 'session_id': sid,
                                'origin_chat': origin})
            await chat(page)
            (failed if page.refused else sent).append(agent)
        except Exception as exc:  # noqa: BLE001 - one assistant failing must not lose the others
            print(f"[send to assistants] {agent.get('slug')}: {type(exc).__name__}: {exc}")
            failed.append(agent)
    return receipt(sent, failed)
