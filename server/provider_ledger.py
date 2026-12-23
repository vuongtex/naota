"""The owner's book of AI providers: card order, model per card, keys, rests.

Ledger is a thin view over the `model` section of the settings. It keeps no copy,
so build one whenever needed and save `ledger.model` after a change.
RestBook remembers which accounts ran out of quota; keep one per process.
"""
from __future__ import annotations

import json
import math
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

CLAUDE_CODE = "anthropic-cli"
LEVELS = ("off", "low", "medium", "high", "xhigh", "ultra")
DEFAULT_LEVEL = "high"
LABEL_MAX = 80  # a full email address: 64 before the @, plus a common domain

# Where the oldest installs kept a model name; other providers had none.
_OLD_MODEL_FIELDS = {
    CLAUDE_CODE: "claude_model",
    "anthropic-api": "claude_model",
    "openrouter": "openrouter_model",
}
# Default names as (Vietnamese, English); the caller's `pick` chooses between them.
_KEY_TITLE = ("Khoá {n}", "Key {n}")
_LOGIN_TITLE = ("Tài khoản {n}", "Account {n}")


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _names(values: Any) -> list[str]:
    """Clean provider ids, first mention wins."""
    if not isinstance(values, (list, tuple, set, frozenset)):
        return []
    return list(dict.fromkeys(name for name in map(_text, values) if name))


def _level(value: Any) -> str:
    return value if isinstance(value, str) and value in LEVELS else DEFAULT_LEVEL


def _is_level(value: Any) -> bool:
    return isinstance(value, str) and value in LEVELS


def _seconds(value: Any) -> float | None:
    """A usable number, or None: providers and damaged files both send junk."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def nearest_level(choice: Any, supported: Iterable[str] | None) -> str:
    """The level a model really runs for the owner's choice; ties go to the lower."""
    ranks = [LEVELS.index(level) for level in (supported or ()) if _is_level(level)]
    if not ranks or choice == "off":  # "off" sends no thinking request, so any model runs it
        return "off"
    wanted = LEVELS.index(_level(choice))
    return LEVELS[min(ranks, key=lambda rank: (abs(rank - wanted), rank))]


@dataclass(frozen=True)
class Account:
    id: str
    label: str  # as stored; empty when the owner never named it
    title: str  # what to show, in the reader's language
    enabled: bool
    key: str = field(repr=False)  # never let a log line print it
    rest_until: float = 0.0  # 0 when not resting


class RestBook:
    """Accounts out of quota, by "<provider>:<account id>". Safe from any thread.

    Times the provider stated go to disk. Estimates live in memory only.
    """

    def __init__(self, state_dir: str | os.PathLike | None,
                 clock: Callable[[], float] = time.time):
        self._path = Path(state_dir) / "account_rest.json" if state_dir else None
        self._clock = clock
        self._cond = threading.Condition()
        self._stated: dict[str, float] = {}
        self._guessed: dict[str, float] = {}
        self._loaded = self._dirty = self._writing = False

    @staticmethod
    def _slot(provider: str, account_id: str | None) -> str:
        return f"{provider}:{account_id or '-'}"

    def load(self) -> None:
        """Read the file once. Call at startup so no later call touches the disk."""
        with self._cond:
            if self._loaded:
                return
            self._loaded = True
            if self._path is None:
                return
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
            except (OSError, ValueError, RecursionError):
                return
            if isinstance(data, dict):
                for slot, value in data.items():
                    until = _seconds(value)
                    if until is not None:
                        self._stated[slot] = until

    def rest(self, provider: str, account_id: str | None = None, *,
             seconds: float | None = None, until: float | None = None,
             stated: bool = False) -> bool:
        """Rest an account for `seconds` or until an epoch time.

        `stated` means the provider itself gave the time. False when the time is
        unusable or already past, and then nothing changes.
        """
        self.load()
        now = self._clock()
        length = _seconds(seconds)
        end = now + length if length is not None else _seconds(until)
        if end is None or not now < end < math.inf:
            return False
        slot = self._slot(provider, account_id)
        with self._cond:
            if stated:
                self._stated[slot] = end
                self._guessed.pop(slot, None)  # a fact replaces our estimate
                self._save_soon()
            else:
                self._guessed[slot] = end
        return True

    def clear(self, provider: str, account_id: str | None = None) -> None:
        self.load()
        slot = self._slot(provider, account_id)
        with self._cond:
            self._guessed.pop(slot, None)
            if self._stated.pop(slot, None) is not None:
                self._save_soon()

    def until(self, provider: str, account_id: str | None = None) -> float:
        """Epoch second the rest ends, 0.0 when the account may be used."""
        self.load()
        slot = self._slot(provider, account_id)
        with self._cond:
            end = max(self._stated.get(slot, 0.0), self._guessed.get(slot, 0.0))
        return end if end > self._clock() else 0.0

    def flush(self, timeout: float | None = None) -> bool:
        """Wait until pending changes reached the disk. Blocks: not for the event loop."""
        with self._cond:
            if not self._cond.wait_for(lambda: not self._writing, timeout):
                return False
            if not self._dirty:
                return True
            self._writing = True
        self._drain()
        return True

    def _save_soon(self) -> None:
        # Lock held. The disk work happens on a short-lived thread, so callers on
        # the event loop never wait; a burst of changes shares one write.
        if self._path is None:
            return
        self._dirty = True
        if self._writing:
            return
        self._writing = True
        try:
            threading.Thread(target=self._drain, name="account-rest-save").start()
        except RuntimeError:  # no new threads while Python shuts down: flush() writes
            self._writing = False

    def _drain(self) -> None:
        while True:
            with self._cond:
                if not self._dirty:
                    self._writing = False
                    self._cond.notify_all()
                    return
                self._dirty = False
                now = self._clock()
                active = {slot: end for slot, end in self._stated.items() if end > now}
            try:
                self._write(active)
            except OSError:
                pass  # memory still holds it, and the next write carries everything

    def _write(self, data: dict[str, float]) -> None:
        assert self._path is not None
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(data, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, self._path)


class Ledger:
    """Reads and edits the `model` settings in place.

    key_fields: provider id to the name of its old single-key field. A provider
    missing from it runs on a plan, so its accounts are logins without keys.
    pick: given the Vietnamese and the English wording, returns the one for the
    reader. The language itself is never looked at here.
    Edits are not locked: the caller holds its own settings lock around
    read, edit and save.
    """

    def __init__(self, model: Any, rests: RestBook, key_fields: Mapping[str, str],
                 pick: Callable[[str, str], str] = lambda vi, en: vi):
        self.model: dict[str, Any] = model if isinstance(model, dict) else {}
        self.rests = rests
        self._key_fields = key_fields
        self._pick = pick

    # Raw access that tolerates damage

    def _peek(self, table: str, name: str) -> dict:
        """One entry of a table for reading; {} when missing or damaged."""
        rows = self.model.get(table)
        row = rows.get(name) if isinstance(rows, dict) else None
        return row if isinstance(row, dict) else {}

    def _table(self, name: str) -> dict:
        """A table for writing; one of the wrong type is replaced."""
        if not isinstance(self.model.get(name), dict):
            self.model[name] = {}
        return self.model[name]

    def _entry(self, table: str, name: str) -> dict:
        rows = self._table(table)
        if not isinstance(rows.get(name), dict):
            rows[name] = {}
        return rows[name]

    # Order of the cards

    def _old_main(self) -> tuple[str, str | None]:
        """Main provider and model from the old fields; model None on a blank install."""
        main = self.model.get("main")
        if isinstance(main, dict) and _text(main.get("provider")):
            return _text(main["provider"]), _text(main.get("model"))
        engine = _text(self.model.get("engine"))
        provider = CLAUDE_CODE if engine in ("", "cli") else engine
        name = _text(self.model.get(_OLD_MODEL_FIELDS.get(provider, "")))
        return provider, name if name or engine else None

    def order(self, signed_in: Iterable[str] | None = None) -> list[str]:
        """Cards from first to last. With `signed_in`, only those, newcomers last."""
        book = _names(self.model.get("order")) or [self._old_main()[0]]
        if signed_in is None:
            return book
        live = _names(list(signed_in))
        return [p for p in book if p in live] + [p for p in live if p not in book]

    def primary(self, signed_in: Iterable[str] | None = None) -> str:
        """The main card. With nobody signed in, the first card of the book."""
        return (self.order(signed_in) or self.order())[0]

    def save_order(self, order: Iterable[str]) -> bool:
        new = _names(list(order))
        if not new:
            return False
        # An untouched card borrows its profile from the old fields or the old
        # main card, so pin down what runs today before anything moves.
        self._freeze([*self.order(), *new])
        aux = self.model.get("auxiliary")
        if new[0] != self.primary() and isinstance(aux, dict) and self._aux_set(aux):
            aux["auto"] = self._aux_auto()
        self.model["order"] = new
        self._sync_main()
        return True

    def promote(self, provider: str, model: str | None = None) -> None:
        """Make a card the main one, optionally with a new model."""
        provider = _text(provider)
        if not provider:
            return
        self.save_order([provider, *self.order()])
        if model is not None:
            self.set_profile(provider, model=model)

    def connect(self, provider: str, signed_in: Iterable[str] = ()) -> None:
        """Add a new provider last. `signed_in` keeps visible unsaved cards ahead of it."""
        provider = _text(provider)
        book = self.order()
        if provider and provider not in book:
            others = [p for p in _names(list(signed_in)) if p != provider]
            self.save_order([*book, *others, provider])

    def remove(self, provider: str, signed_in: Iterable[str] = ()) -> None:
        """Take a card out. Its profile stays, for the day it is connected again."""
        provider = _text(provider)
        book = self.order()
        if provider in book:
            rest = [p for p in book if p != provider]
            # save_order ignores an empty list, so the very last card stays.
            self.save_order(rest or [p for p in _names(list(signed_in)) if p != provider])

    # Card profiles

    def _saved_profile(self, table: str, provider: str) -> dict[str, str] | None:
        row = self._peek(table, provider)
        if not any(isinstance(row.get(part), str) for part in ("model", "reasoning")):
            return None
        return {"model": _text(row.get("model")), "reasoning": _level(row.get("reasoning"))}

    def profile(self, provider: str) -> dict[str, str]:
        """The owner's model and thinking level for a card. Empty model: provider picks."""
        saved = self._saved_profile("profiles", provider)
        if saved:
            return saved
        start = (self._saved_profile("defaults", provider)
                 or {"model": "", "reasoning": DEFAULT_LEVEL})
        old_main, old_model = self._old_main()
        if provider == old_main:
            if old_model is not None:
                start["model"] = old_model
            if old_model is not None or _text(self.model.get("reasoning")):
                start["reasoning"] = _level(self.model.get("reasoning"))
        return start

    def set_profile(self, provider: str, *, model: str | None = None,
                    reasoning: str | None = None) -> None:
        """Change one or both parts; None leaves a part alone, "" empties the model."""
        provider = _text(provider)
        if not provider:
            return
        self._freeze([provider])
        row = self._entry("profiles", provider)
        if model is not None:
            row["model"] = _text(model)
        if reasoning is not None:
            row["reasoning"] = _level(reasoning)
        if provider == self.primary():
            self._sync_main()

    def _freeze(self, providers: Iterable[str]) -> None:
        for provider in [*providers, self._old_main()[0]]:
            if not self._saved_profile("profiles", provider):
                current = self.profile(provider)
                self._entry("profiles", provider).update(current)

    def _sync_main(self) -> None:
        """Copy the main card into the old fields that much of the app still reads."""
        provider = self.primary()
        profile = self.profile(provider)
        if not isinstance(self.model.get("main"), dict):
            self.model["main"] = {}
        self.model["main"].update(provider=provider, model=profile["model"])
        self.model["reasoning"] = profile["reasoning"]

    # Accounts and whose turn it is

    def _account_rows(self, provider: str) -> list[dict] | None:
        """Healthy stored rows, or None when no list was ever saved."""
        lists = self.model.get("accounts")
        raw = lists.get(provider) if isinstance(lists, dict) else None
        if not isinstance(raw, list):
            return None
        rows: dict[str, dict] = {}
        for row in raw:
            if isinstance(row, dict) and _text(row.get("id")):
                rows.setdefault(row["id"], row)
        # A list with nothing readable in it is damage, not "the owner removed all".
        return list(rows.values()) if rows or not raw else None

    def _old_key(self, provider: str) -> str:
        key = self.model.get(self._key_fields.get(provider, ""))
        return key if _text(key) else ""

    def accounts(self, provider: str) -> list[Account]:
        """Accounts of a card, top one first, with keys."""
        stored_keys = self.model.get("account_keys")
        keys = dict(stored_keys) if isinstance(stored_keys, dict) else {}
        rows = self._account_rows(provider)
        if not rows:  # never saved, or an empty list beside a key in the old field
            old_key = self._old_key(provider)
            # A fixed id, so every read and every retry of the upgrade agree on it.
            rows = [{"id": f"{provider}-1"}] if old_key else []
            keys[f"{provider}-1"] = old_key
        wording = _KEY_TITLE if provider in self._key_fields else _LOGIN_TITLE
        found = []
        for number, row in enumerate(rows, 1):
            label = row.get("label") if _text(row.get("label")) else ""
            key = keys.get(row["id"]) if provider in self._key_fields else ""
            found.append(Account(
                id=row["id"], label=label, title=label or self._pick(*(w.format(n=number) for w in wording)),
                enabled=row.get("enabled") is not False,
                key=key if isinstance(key, str) else "",
                rest_until=self.rests.until(provider, row["id"])))
        return found

    def save_accounts(self, provider: str, items: Iterable[Mapping[str, Any]]) -> list[Account]:
        """Replace a card's list. Each item: id, label, enabled, key, all optional.

        A part left out keeps its stored value, and so does an empty key. No id
        means a new account. Accounts not listed lose their key and their rest.
        """
        if not isinstance(items, (list, tuple)):
            # Reading junk as "empty" would erase every key.
            raise TypeError("items must be a list of accounts")
        keyed = provider in self._key_fields
        before = {account.id: account for account in self.accounts(provider)}
        rows = {row["id"]: row for row in self._account_rows(provider) or []}
        keys = self._table("account_keys")
        elsewhere = self._ids_elsewhere(provider)
        saved: dict[str, dict] = {}
        for item in items:
            if not isinstance(item, Mapping):
                continue
            account_id = item.get("id")
            if not _text(account_id):
                account_id = self._new_id(provider, {*keys, *elsewhere, *before, *saved})
            elif account_id in saved:
                continue
            elif keyed and account_id not in before and account_id in {*keys, *elsewhere}:
                # Taking another provider's id would hand over its key.
                account_id = self._new_id(provider, {*keys, *elsewhere, *before, *saved})
            old = before.get(account_id)
            row = dict(rows.get(account_id, {}), id=account_id)
            label = item.get("label")
            if isinstance(label, str) and (old is None or label != old.label):
                row["label"] = label.strip()[:LABEL_MAX]
            row.setdefault("label", "")
            if isinstance(item.get("enabled"), bool):
                row["enabled"] = item["enabled"]
            row.setdefault("enabled", True)
            if keyed:
                key = _text(item.get("key")) or (old.key if old else "")
                if key:
                    keys[account_id] = key
                if old and key != old.key:
                    self.rests.clear(provider, account_id)  # the rest was the old key's
            saved[account_id] = row
        for account_id in before.keys() - saved.keys():
            if keyed and account_id not in elsewhere:
                keys.pop(account_id, None)
            self.rests.clear(provider, account_id)
        self._table("accounts")[provider] = list(saved.values())
        if keyed:
            self.model[self._key_fields[provider]] = ""  # or an emptied list would show it again
        accounts = self.accounts(provider)
        if keyed:
            self.model[self._key_fields[provider]] = next(
                (a.key for a in accounts if a.enabled and a.key), "")
        return accounts

    def _ids_elsewhere(self, provider: str) -> set[str]:
        others = {*self._table("accounts"), *self._key_fields} - {provider}
        return {account.id for other in others for account in self.accounts(other)}

    @staticmethod
    def _new_id(provider: str, taken: set[str]) -> str:
        while True:
            account_id = f"{provider}-{secrets.token_hex(4)}"
            if account_id not in taken:
                return account_id

    def current_account(self, provider: str) -> Account | None:
        """The account to use now, or None when the card has no usable one."""
        usable = [a for a in self.accounts(provider)
                  if a.enabled and (a.key or provider not in self._key_fields)]
        # All resting: use the first anyway, so the owner sees the provider's own
        # error instead of a misleading "no key".
        return next((a for a in usable if not a.rest_until), usable[0] if usable else None)

    def rest_key(self, key: str, provider: str | None = None, *,
                 seconds: float | None = None, until: float | None = None,
                 stated: bool = False) -> list[tuple[str, str]]:
        """Rest whichever account holds this key; returns (provider, account id) pairs.

        The same key pasted twice shares one quota, so every holder rests.
        """
        if not _text(key):
            return []
        providers = [provider] if provider else list(self._key_fields)
        return [(name, account.id) for name in providers for account in self.accounts(name)
                if account.key == key and self.rests.rest(
                    name, account.id, seconds=seconds, until=until, stated=stated)]

    # Background work

    @staticmethod
    def _aux_set(aux: dict) -> bool:
        return bool(_text(aux.get("provider")) or _text(aux.get("model")))

    def _aux_auto(self) -> bool:
        aux = self.model.get("auxiliary")
        if not isinstance(aux, dict):
            return True
        if isinstance(aux.get("auto"), bool):
            return aux["auto"]
        if not self._aux_set(aux):
            return True
        main = self.primary()
        start = self._saved_profile("defaults", main) or {"model": ""}
        chosen = (_text(aux.get("provider")) or CLAUDE_CODE, _text(aux.get("model")))
        return chosen == (main, start["model"])

    def background(self, kind: str = "light",
                   signed_in: Iterable[str] | None = None) -> dict[str, Any]:
        """Model for background work: "light" for NAOTA's own chores, "mid" for the owner's."""
        aux = self.model.get("auxiliary")
        aux = aux if isinstance(aux, dict) else {}
        auto = self._aux_auto()
        if auto:
            provider = self.primary(signed_in)
            model = (_text(self._peek("auto_background", provider).get(kind))
                     or self._unattended(provider)["model"])
        else:
            provider = _text(aux.get("provider")) or CLAUDE_CODE
            model = _text(aux.get("model"))
        return {"provider": provider, "model": model,
                "reasoning": _level(aux.get("reasoning")), "auto": auto}

    def set_background(self, *, auto: bool | None = None, provider: str | None = None,
                       model: str | None = None, reasoning: str | None = None) -> None:
        """Edit the background choice. Naming a provider or model means hand-picked."""
        mode = self._aux_auto()
        if not isinstance(self.model.get("auxiliary"), dict):
            self.model["auxiliary"] = {}
        aux = self.model["auxiliary"]
        if provider is not None:
            if _text(provider) != _text(aux.get("provider")):
                aux["model"] = ""  # the old name belongs to the other provider
            aux["provider"] = _text(provider)
        if model is not None:
            aux["model"] = _text(model)
        if reasoning is not None:
            aux["reasoning"] = _level(reasoning)
        picked = provider is not None or model is not None
        aux["auto"] = auto if auto is not None else (False if picked else mode)

    def set_auto_models(self, provider: str, *, light: str | None = None,
                        mid: str | None = None) -> None:
        """Record NAOTA's own light and mid picks for a provider."""
        row = self._entry("auto_background", provider)
        for kind, name in (("light", light), ("mid", mid)):
            if name is not None:
                row[kind] = _text(name)

    def _unattended(self, provider: str) -> dict[str, str]:
        """A card's profile when nobody watches: never leave the model to the tool,
        which tends to pick the dearest one."""
        card = self.profile(provider)
        start = self._saved_profile("defaults", provider)
        if card["model"] or not start or not start["model"]:
            return card
        # A level other than the standard one can only be the owner's own choice.
        chosen = card["reasoning"] != DEFAULT_LEVEL
        return {"model": start["model"],
                "reasoning": card["reasoning"] if chosen else start["reasoning"]}

    def background_plan(self, kind: str = "light", *,
                        agent_model: Mapping[str, Any] | None = None,
                        plan_providers: Iterable[str] = (),
                        signed_in: Iterable[str] | None = None) -> list[dict[str, str]]:
        """What to try for one background job, in order.

        Each entry: provider, model, reasoning, role ("background", "primary" or
        "fallback"). `agent_model` replaces the background model for this job.
        """
        signed_in = None if signed_in is None else list(signed_in)
        plans = set(plan_providers)
        first = self.background(kind, signed_in)
        if isinstance(agent_model, Mapping) and self._aux_set(dict(agent_model)):
            level = agent_model.get("reasoning")
            first = {"provider": _text(agent_model.get("provider")) or CLAUDE_CODE,
                     "model": _text(agent_model.get("model")),
                     "reasoning": level if _is_level(level) else first["reasoning"]}
        tries = [("background", first["provider"], first)]
        for place, provider in enumerate(self.order(signed_in)):
            tries.append(("fallback" if place else "primary", provider,
                          self._unattended(provider)))
        seen: set[tuple[str, str]] = set()
        plan = []
        for role, provider, setup in tries:
            # A plan's quota belongs to the login, so another model there fails too.
            mark = (provider, "" if provider in plans else setup["model"])
            if mark not in seen:
                seen.add(mark)
                plan.append({"provider": provider, "model": setup["model"],
                             "reasoning": setup["reasoning"], "role": role})
        return plan

    # Pins

    def pin_chat(self, chat_id: str | int, provider: str, model: str = "") -> None:
        """Pin a Telegram chat to a provider and model; no provider unpins."""
        if not _text(provider):
            self.unpin_chat(chat_id)
            return
        self._entry("telegram_chats", str(chat_id)).update(
            provider=_text(provider), model=_text(model))

    def unpin_chat(self, chat_id: str | int) -> None:
        self._table("telegram_chats").pop(str(chat_id), None)

    def chat_model(self, chat_id: str | int,
                   signed_in: Iterable[str] | None = None) -> dict[str, Any]:
        """What a Telegram chat runs: its pin, otherwise the main card."""
        return self._pinned(self._peek("telegram_chats", str(chat_id)), signed_in)

    def _pinned(self, row: dict, signed_in: Iterable[str] | None) -> dict[str, Any]:
        provider = _text(row.get("provider"))
        pinned = bool(provider)
        provider = provider or self.primary(signed_in)
        card = self.profile(provider)
        return {"provider": provider, "model": _text(row.get("model")) if pinned else card["model"],
                "reasoning": card["reasoning"], "pinned": pinned}

    def pin_agent_model(self, brain: str, agent: str, provider: str, model: str = "") -> None:
        """Model for chatting with one assistant; no provider unpins it."""
        provider = _text(provider)
        self._edit_agent(brain, agent, provider=provider, model=_text(model) if provider else "")

    def pin_agent_reasoning(self, brain: str, agent: str, reasoning: str | None) -> None:
        """Thinking level for chatting with one assistant; an unknown level unpins it."""
        self._edit_agent(brain, agent, reasoning=reasoning if _is_level(reasoning) else "")

    def _edit_agent(self, brain: str, agent: str, **parts: Any) -> None:
        slot = f"{brain}|{agent}"
        row = self._entry("agent_chats", slot)
        row.update(parts)
        if not any(row.values()):
            del self.model["agent_chats"][slot]

    def agent_model(self, brain: str, agent: str,
                    signed_in: Iterable[str] | None = None) -> dict[str, Any]:
        """What a chat with this assistant runs, and which halves are pinned."""
        row = self._peek("agent_chats", f"{brain}|{agent}")
        found = self._pinned(row, signed_in)
        found["reasoning_pinned"] = _is_level(row.get("reasoning"))
        if found["reasoning_pinned"]:
            found["reasoning"] = row["reasoning"]
        return found

    def core_reasoning(self) -> str | None:
        """Thinking level of Naota Core, None when never chosen."""
        level = self.model.get("core_reasoning")
        return level if _is_level(level) else None

    def set_core_reasoning(self, reasoning: str) -> None:
        self.model["core_reasoning"] = _level(reasoning)

    # One-time upgrades. Each step can run again, and the flag goes in last, so an
    # upgrade cut short simply starts over.

    def _upgraded(self, flag: str) -> bool:
        version = self.model.get(flag)
        return isinstance(version, int) and version >= 1

    def upgrade_routing(self, *, signed_in: Iterable[str], defaults: Mapping[str, Any],
                        known_chats: Iterable[str | int]) -> bool:
        """Move an old install to the current book. True when something changed."""
        if self._upgraded("routing_version"):
            return False
        for provider, start in defaults.items():
            if isinstance(start, Mapping) and not self._saved_profile("defaults", provider):
                self._entry("defaults", provider).update(
                    model=_text(start.get("model")), reasoning=_level(start.get("reasoning")))
        self.model["order"] = _names([*self.order(), *signed_in])
        if self.primary() != self._old_main()[0]:
            self._freeze([self.primary()])  # the sync is about to overwrite the old main
        self._sync_main()
        for provider in self._key_fields:
            self._adopt_old_key(provider)
        first = self.primary()
        start = self._saved_profile("defaults", first)
        aux = self.model.get("auxiliary")
        aux = aux if isinstance(aux, dict) else {}
        if start and not self._aux_set(aux) and aux.get("auto") is not False:
            level = aux.get("reasoning")
            self.model["auxiliary"] = {**aux, "provider": first, "model": start["model"],
                                       "reasoning": level if _is_level(level) else start["reasoning"]}
        shared = self.model.get("telegram")
        if isinstance(shared, dict) and _text(shared.get("provider")):
            for chat_id in known_chats:
                if not _text(self._peek("telegram_chats", str(chat_id)).get("provider")):
                    self.pin_chat(chat_id, shared["provider"], _text(shared.get("model")))
            shared.update(provider="", model="")
        self.model["routing_version"] = 1
        return True

    def _adopt_old_key(self, provider: str) -> None:
        """Turn the single old key into the first account."""
        old_key = self._old_key(provider)
        accounts = self.accounts(provider)
        if not old_key or not accounts:
            return
        if self._account_rows(provider) is None:
            self._table("accounts")[provider] = [{"id": accounts[0].id, "label": "", "enabled": True}]
        if self._account_rows(provider) and not any(
                self._table("account_keys").get(a.id) for a in accounts):
            self._table("account_keys")[accounts[0].id] = old_key

    def upgrade_reasoning(self) -> bool:
        """Lift the "off" an old default left behind to "high", once."""
        if self._upgraded("reasoning_default_version"):
            return False
        rows = [self.model, self.model.get("auxiliary")]
        for table in ("profiles", "defaults"):
            entries = self.model.get(table)
            rows.extend(entries.values() if isinstance(entries, dict) else ())
        for row in rows:
            if isinstance(row, dict) and row and row.get("reasoning") in (None, "", "off"):
                row["reasoning"] = DEFAULT_LEVEL
        if self.model.get("core_reasoning") == "off":
            self.model["core_reasoning"] = DEFAULT_LEVEL
        # Not a full sync: this may run on an install the other upgrade has not seen.
        self.model["reasoning"] = self.profile(self.primary())["reasoning"]
        self.model["reasoning_default_version"] = 1
        return True
