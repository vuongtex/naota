"""Circuit breaker for subscription plans whose provider banned an account.

One banned account pauses its whole plan, because moving straight on to the next
account of the same provider is the fastest way to lose that one too. Only the
owner reopens a plan; time passing or signing in again never does.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, NamedTuple

log = logging.getLogger(__name__)

STATE_FILE = "plan_bans.json"
FIRST_ACCOUNT = "main"

# plan code: (card name, provider name)
PLANS = {
    "openai-oauth": ("ChatGPT", "OpenAI"),
    "anthropic-cli": ("Claude Code", "Anthropic"),
    "grok-cli": ("Grok Build", "xAI"),
    "antigravity-cli": ("Antigravity CLI", "Google"),
}

# Provider wording. Checked for every plan: one plan may serve another vendor's models.
_BAN = re.compile(
    "|".join(map(re.escape, (
        "disabled in this account for violation of Terms of Service",
        "submit an appeal to continue using this product",
        "account_deactivated",
        "account has been deactivated",
        "organization has been disabled",
    ))),
    re.IGNORECASE,
)
# A line about an outside connection. "rmcp" is an MCP library that signs its own log lines.
_MCP = re.compile(r"(?<![a-z0-9])r?mcp", re.IGNORECASE)
_COLOUR = re.compile(r"\x1b\[[0-9;]*m")

SCAN_CHARS = 20_000
QUOTE_CHARS = 240
QUOTE_LEAD = 60
LABEL_CHARS = 60
REPLACE_TRIES = 8
REPLACE_WAIT = 0.005

_TEXT = {
    "vi": {
        "refusal": "Thẻ {card} đang tạm ngắt. Bạn mở hộp thông báo để xem lý do và cách mở lại.",
        "named": 'tài khoản "{name}"',
        "numbered": "tài khoản số {n}",
        "what": '{provider} đã khoá {who} của thẻ {card}. Họ nói: "{words}"',
        "rest": "NAOTA đã tạm ngắt cả thẻ {card}. Các tài khoản khác của thẻ được để yên, "
                "vì dùng tiếp ngay lúc này dễ bị khoá theo.",
        "alone": "NAOTA đã tạm ngắt thẻ {card}.",
        "work": "Việc mới sẽ chạy bằng thẻ khác bạn đã nối. Nếu không còn thẻ nào khác, "
                "việc sẽ đứng lại tới khi bạn mở lại thẻ này.",
        "appeal": "Bạn cần làm gì:\n1. Gửi kháng nghị cho {provider}, xin họ xem lại và mở khoá tài khoản.",
        "switch": "2. Muốn dùng lại thẻ ngay: vào trang Models, tắt hoặc gỡ {who}. "
                  "Nếu có thêm tài khoản bị khoá thì tắt cả tài khoản đó, thẻ sẽ chạy lại.\n"
                  "3. Nếu {provider} đã mở khoá tài khoản: vào trang Models, chọn lại thẻ {card} làm thẻ chính.",
        "choose": "2. Khi {provider} đã mở khoá tài khoản: vào trang Models, chọn lại thẻ {card} làm thẻ chính.",
        "never": "Thẻ không tự mở lại. Chỉ đăng nhập lại thì thẻ vẫn ngắt.",
    },
    "en": {
        "refusal": "The {card} card is paused. Open your notifications to see why and how to turn it back on.",
        "named": 'the account "{name}"',
        "numbered": "account number {n}",
        "what": '{provider} has banned {who} on your {card} card. They said: "{words}"',
        "rest": "NAOTA has paused the whole {card} card. Your other accounts on it are left alone, "
                "because using them right now could get them banned too.",
        "alone": "NAOTA has paused the {card} card.",
        "work": "New work will run on another card you have connected. If there is no other card, "
                "work will wait until you turn this one back on.",
        "appeal": "What to do:\n1. Send {provider} an appeal and ask them to review and unlock the account.",
        "switch": "2. To use the card again now: on the Models page, turn off or remove {who}. "
                  "If more accounts were banned, turn those off too and the card will run again.\n"
                  "3. If {provider} has unlocked the account: on the Models page, pick {card} as your main card again.",
        "choose": "2. Once {provider} has unlocked the account: on the Models page, pick {card} as your main card again.",
        "never": "The card will not come back by itself. Signing in again is not enough.",
    },
}


class Ban(NamedTuple):
    account: str
    since: float  # epoch seconds of the first report
    words: str  # what the provider said


class _Account(NamedTuple):
    id: str
    label: str
    enabled: bool


class _Snapshot(NamedTuple):
    stamp: object  # identity of the file version this state goes with
    state: dict[str, dict[str, dict[str, Any]]]
    saved: bool


class _Notice(NamedTuple):
    account: str
    words: str
    accounts: list[_Account] | None
    key: str


def ban_words(engine_error: object) -> str:
    """Return the provider's ban sentence found in an engine's own error, or "".

    Never pass text written by the AI: it can quote a customer, an email or a web page.
    """
    best = ""
    for line in str(engine_error or "")[:SCAN_CHARS].splitlines():
        if _MCP.search(line):
            continue
        for match in _BAN.finditer(line):
            # The longest wins: a full sentence tells the owner more than a bare error code.
            best = max(best, _quote(line, match), key=len)
    return best


def _quote(line: str, match: re.Match[str]) -> str:
    """Cut the sentence around a match, stopping at the quotes of a JSON error."""
    low = max(0, match.start() - QUOTE_LEAD)
    opening = line.rfind('"', low, match.start())
    start = low if opening < 0 else opening + 1
    limit = min(len(line), start + QUOTE_CHARS)
    closing = line.find('"', match.end(), limit)
    end = limit if closing < 0 else closing
    before = "..." if opening < 0 and low > 0 else ""
    after = "..." if closing < 0 and limit < len(line) else ""
    return before + _plain(line[start:end]).strip(" \\") + after


def _plain(text: str) -> str:
    """One printable line; also drops lone surrogates that an inbox could not encode."""
    text = _COLOUR.sub("", text)
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _account_id(account: object) -> str:
    return str(account or "").strip() or FIRST_ACCOUNT


def _parse(raw: bytes) -> dict[str, dict[str, dict[str, Any]]]:
    """Read the state file, dropping only the parts that make no sense."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))  # Notepad may add a BOM
    except (ValueError, RecursionError):
        log.warning("%s is damaged, treating it as empty", STATE_FILE)
        return {}
    state: dict[str, dict[str, dict[str, Any]]] = {}
    for plan, bans in data.items() if isinstance(data, dict) else ():
        for account, ban in bans.items() if isinstance(bans, dict) else ():
            if isinstance(ban, dict):
                at, text = ban.get("at"), ban.get("text")
                good = isinstance(at, (int, float)) and abs(at) < math.inf
                state.setdefault(plan, {})[account] = {
                    "at": at if good else 0,
                    "text": text if isinstance(text, str) else "",
                }
    return state


class PlanBreaker:
    """Remembers banned accounts and answers whether a plan is paused.

    Any thread may call any method. `is_paused`, `bans` and `refusal` are cheap enough
    for the event loop; the other methods write to disk and belong in a worker thread.

    list_accounts(plan): the plan's accounts in the owner's order, each a mapping with
        `id`, `label` and `enabled`.
    send_notice(text, key): puts a message in the owner's inbox; the inbox drops repeats of a key.
    language(): "vi" or "en", asked each time a sentence is written.
    """

    def __init__(
        self,
        state_dir: str | os.PathLike[str],
        list_accounts: Callable[[str], Iterable[Mapping[str, Any]]],
        send_notice: Callable[[str, str], object],
        language: Callable[[], str],
        now: Callable[[], float] = time.time,
    ) -> None:
        self._path = Path(state_dir) / STATE_FILE
        self._list_accounts = list_accounts
        self._send_notice = send_notice
        self._language = language
        self._now = now
        # Held during disk writes, so status questions must never wait for it.
        self._write_lock = threading.Lock()
        self._swap_lock = threading.Lock()
        self._snapshot = _Snapshot(object(), {}, True)  # this stamp matches no file
        self._owner_moves = 0
        self._unsent: dict[str, _Notice] = {}

    # Status

    def is_paused(self, plan: str) -> bool:
        return bool(self._fresh().state.get(plan))

    def bans(self, plan: str) -> list[Ban]:
        """The plan's banned accounts, earliest first."""
        found = self._fresh().state.get(plan, {})
        return sorted((Ban(a, b["at"], b["text"]) for a, b in found.items()), key=lambda ban: ban.since)

    def refusal(self, plan: str) -> str:
        """What a direct call (voice, images) should answer instead of running; "" when it may run."""
        return self._say("refusal", card=PLANS.get(plan, (plan,))[0]) if self.is_paused(plan) else ""

    # Reports

    def report_engine_error(self, plan: str, account: str | None, *, engine_error: object) -> bool:
        """Pause the plan if this error is a ban. True means: do not try its next account.

        `engine_error` is what the engine itself failed with (stderr, an API error body).
        Never pass an AI answer: anyone chatting with a bot could then pause the owner's plan.
        """
        words = ban_words(engine_error)
        if not words or plan not in PLANS:
            return False
        account = _account_id(account)
        while True:
            moves = self._owner_moves
            accounts = self._accounts(plan)
            with self._write_lock:
                if moves != self._owner_moves:
                    continue  # the owner acted while we were reading the list, so it may be stale
                if self._already_handled(account, accounts):
                    return self.is_paused(plan)
                self._record(plan, account, words, accounts)
                notice = self._unsent.pop(plan, None)
            if notice:
                self._deliver(plan, notice)
            return True

    @staticmethod
    def _already_handled(account: str, accounts: list[_Account] | None) -> bool:
        turned_off = any(a.id == account and not a.enabled for a in accounts or ())
        return turned_off and any(a.enabled for a in accounts or ())

    def _record(self, plan: str, account: str, words: str, accounts: list[_Account] | None) -> None:
        state = self._copy()
        bans = state.setdefault(plan, {})
        if not bans:
            # A random key per pause, so the inbox never mistakes a later ban for this one.
            key = f"plan-paused:{plan}:{secrets.token_hex(8)}"
            self._unsent[plan] = _Notice(account, words, accounts, key)
        bans.setdefault(account, {"at": self._now(), "text": words})
        self._store(state)

    def _deliver(self, plan: str, notice: _Notice) -> None:
        try:
            self._send_notice(self._notice_text(plan, notice), notice.key)
        except Exception as error:
            log.warning("could not send the paused notice for %s: %s", plan, type(error).__name__)
            with self._write_lock:
                if self.is_paused(plan):
                    self._unsent.setdefault(plan, notice)  # the next report tries again

    # Owner actions

    def account_turned_off(self, plan: str, account: str | None) -> None:
        """Call after the owner disabled or removed an account, once the list shows it."""
        self._forget(plan, _account_id(account))

    def plan_chosen(self, plan: str) -> None:
        """Call when the owner picks the plan by hand, never from automatic switching or sign-in."""
        self._forget(plan, None)

    def _forget(self, plan: str, account: str | None) -> None:
        with self._write_lock:
            self._owner_moves += 1
            state = self._copy()
            bans = state.pop(plan, {})
            if account is not None:
                bans.pop(account, None)
                if bans:
                    state[plan] = bans
            if plan not in state:
                self._unsent.pop(plan, None)
            self._store(state)

    # Words

    def _say(self, sentence: str, **values: object) -> str:
        try:
            language = "vi" if self._language() == "vi" else "en"
        except Exception:
            language = "vi"
        return _TEXT[language][sentence].format(**values)

    def _notice_text(self, plan: str, notice: _Notice) -> str:
        card, provider = PLANS[plan]
        accounts = notice.accounts or []
        place = next((i for i, a in enumerate(accounts) if a.id == notice.account), None)
        label = _plain(accounts[place].label)[:LABEL_CHARS] if place is not None else ""
        if not label and place is None and notice.account != FIRST_ACCOUNT:
            label = _plain(notice.account)[:LABEL_CHARS]
        who = self._say("named", name=label) if label else self._say("numbered", n=(place or 0) + 1)
        many = len(accounts) > 1
        # Only offer the switch when the page really shows one that is still on.
        can_switch = many and place is not None and accounts[place].enabled
        parts = ("what", "rest" if many else "alone", "work", "appeal",
                 "switch" if can_switch else "choose", "never")
        texts = [self._say(p, card=card, provider=provider, who=who, words=notice.words) for p in parts]
        return "{}\n\n{} {}\n\n{}\n{}\n\n{}".format(*texts)

    def _accounts(self, plan: str) -> list[_Account] | None:
        """The owner's list, or None when it cannot be read."""
        try:
            return [
                _Account(_account_id(a["id"]), str(a.get("label") or ""), bool(a["enabled"]))
                for a in self._list_accounts(plan)
            ]
        except Exception as error:
            log.warning("could not read the accounts of %s: %s", plan, type(error).__name__)
            return None

    # Storage

    def _fresh(self) -> _Snapshot:
        """The current state, rereading the file only when it changed on disk."""
        known = self._snapshot
        try:
            stamp = self._stamp(self._path)
            if stamp == known.stamp:
                return known
            if stamp is None and not known.saved:
                return known  # nothing on disk to read, and ours was never written there
            state = _parse(self._path.read_bytes()) if stamp else {}
        except OSError:
            return known  # busy or unreachable: keep what we know and look again next time
        loaded = _Snapshot(stamp, state, True)
        with self._swap_lock:
            # A writer may have moved on while we read; its state is newer than ours.
            if self._snapshot is known:
                self._snapshot = loaded
            return self._snapshot

    @staticmethod
    def _stamp(path: Path) -> tuple[int, int, int] | None:
        try:
            info = os.stat(path)
        except (FileNotFoundError, NotADirectoryError):
            return None
        return info.st_mtime_ns, info.st_size, info.st_ino

    def _copy(self) -> dict[str, dict[str, dict[str, Any]]]:
        return {plan: dict(bans) for plan, bans in self._fresh().state.items()}

    def _store(self, state: dict[str, dict[str, dict[str, Any]]]) -> None:
        """Publish in memory first, so the pause holds at once and survives a full disk."""
        with self._swap_lock:
            if state == self._snapshot.state and self._snapshot.saved:
                return
            self._snapshot = _Snapshot(self._snapshot.stamp, state, False)
        try:
            stamp = self._write(json.dumps(state).encode("ascii"))
        except OSError as error:
            log.warning("could not save %s: %s", STATE_FILE, type(error).__name__)
            return
        with self._swap_lock:
            self._snapshot = _Snapshot(stamp, state, True)

    def _write(self, data: bytes) -> object:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # mkstemp makes a file only this user can open, and the rename keeps that.
        handle, name = tempfile.mkstemp(prefix=STATE_FILE, suffix=".tmp", dir=self._path.parent)
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            stamp = self._stamp(Path(name))
            for left in reversed(range(REPLACE_TRIES)):
                try:
                    os.replace(name, self._path)
                    return stamp
                except PermissionError:  # Windows refuses while someone has the file open
                    if not left:
                        raise
                    time.sleep(REPLACE_WAIT * 2 ** (REPLACE_TRIES - 1 - left))
        except BaseException:
            try:
                os.unlink(name)
            except OSError:
                pass
            raise
        return None
