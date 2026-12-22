"""Customer messages a Telegram bot has received but not finished with, so a restart loses none.

Telegram forgets an update as soon as the next `getUpdates` asks for a later one, while Naota writes
the message to the inbox only when the turn starts, after the quiet wait. A server that stopped in
between (an update of Naota, a bot being saved) lost the message, and everything written while the
server was down was skipped at startup. So each update of a customer bot is kept here BEFORE it is
acknowledged and dropped when its turn ended; `TelegramBot` hands the rest over again after a restart.

No double replies: an update is skipped when its message is already in the inbox, the messages one turn
answered together count as one (`begin` gives them the same mark), and the last acknowledged offset is
stored too. The state is one row of the inbox store (`conversations.sync_state`), per Telegram bot."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Iterable, Optional

KEEP_S = 24 * 3600  # Telegram itself keeps an undelivered update no longer
MAX_HELD = 200
MAX_TRIES = 3  # an update handed over this often without its turn ending is given up
# Telegram may restart its numbering after a week without updates, so an old offset is not used.
OFFSET_FRESH_S = 3 * 86400


class PendingUpdates:
    def __init__(self, token: str, account_id: str) -> None:
        self._key = 'telegram_updates:' + str(token or '').partition(':')[0]
        self._account = str(account_id or '')
        self._state: Optional[dict] = None

    # ---- the stored state ----
    def _load(self) -> dict:
        if self._state is None:
            import conversations

            try:
                state = json.loads(conversations.doc_trang_thai(self._key, '') or '{}')
            except ValueError:
                state = {}
            if not isinstance(state, dict) or not isinstance(state.get('held'), list):
                state = {'offset': 0, 'at': 0, 'held': []}
            self._state = state
        return self._state

    def _save(self) -> None:
        import conversations

        conversations.ghi_trang_thai(self._key, json.dumps(self._load(), ensure_ascii=False))

    # ---- while the bot runs ----
    def hold(self, update: dict) -> None:
        """Keep one update; call it before asking Telegram for a later offset."""
        state = self._load()
        now = time.time()
        state['offset'], state['at'] = int(update['update_id']) + 1, now
        if update.get('message') or update.get('edited_message'):
            state['held'].append({'update': update, 'at': now, 'turn': '', 'tries': 0})
            del state['held'][:-MAX_HELD]
        self._save()

    def begin(self, update_ids: Iterable[int]) -> None:
        """These updates are answered together by the turn that starts now."""
        wanted, mark = set(update_ids), uuid.uuid4().hex[:8]
        for row in self._load()['held']:
            if row['update'].get('update_id') in wanted:
                row['turn'] = mark
        self._save()

    def release(self, update_ids: Iterable[int]) -> None:
        """These updates are dealt with."""
        wanted = set(update_ids)
        state = self._load()
        kept = [row for row in state['held'] if row['update'].get('update_id') not in wanted]
        if len(kept) != len(state['held']):
            state['held'] = kept
            self._save()

    # ---- after a restart ----
    def offset(self) -> int:
        """Where to go on reading; 0 asks Telegram for everything it still holds."""
        state = self._load()
        fresh = time.time() - float(state.get('at') or 0) < OFFSET_FRESH_S
        return int(state.get('offset') or 0) if fresh else 0

    def left_over(self) -> list:
        """[(update, when it was kept)] to hand over again, oldest first. Those already in the inbox are
        dropped."""
        self._state = None  # the bot was rebuilt: read what the previous one stored
        state = self._load()
        oldest = time.time() - KEEP_S
        alive = [
            dict(row, tries=int(row.get('tries') or 0) + 1)
            for row in state['held']
            if isinstance(row, dict) and isinstance(row.get('update'), dict)
        ]
        alive = [r for r in alive if r['tries'] <= MAX_TRIES and float(r.get('at') or 0) > oldest]
        answered = {r['turn'] for r in alive if r.get('turn') and self.known(r['update'])}
        kept = [r for r in alive if r.get('turn') not in answered and not self.known(r['update'])]
        for row in kept:
            row['turn'] = ''
        state['held'] = kept
        self._save()
        return [(row['update'], float(row['at'])) for row in kept]

    def known(self, update: dict) -> bool:
        """Is this update's message in the inbox already?"""
        import conversations

        message: Any = update.get('message') or update.get('edited_message') or {}
        chat, message_id = (message.get('chat') or {}).get('id'), message.get('message_id')
        if chat is None or message_id is None:
            return False
        stored = conversations.known_message_ids('telegram', self._account, str(chat), [message_id])
        return bool(stored)
