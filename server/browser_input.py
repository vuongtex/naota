"""What the owner does to a page: checked, kept in order, one lane per tab.

A page that hangs blocks only its own lane. Moves and scrolls that pile up are
folded together, because only where they end matters.
"""
from __future__ import annotations

import asyncio
import collections
import sys
from typing import Any, Callable

from browser_identity import number

BUTTONS = {"left": 1, "right": 2, "middle": 4}
WRITE_LIMIT, ERASE_LIMIT, COPY_LIMIT, TOUCH_LIMIT = 20_000, 200, 1_000_000, 5
EDITS = {"select_all": "selectAll", "undo": "undo", "redo": "redo"}
ANSWER_SECONDS = 2.0  # after this the next one is sent anyway; the browser keeps the order
LANE_LIMIT = 1000
KEY_LETTERS = 25  # the longest name a key has: TVAudioDescriptionMixDown

# Walks to the element that really has the keyboard, through shadow roots and frames.
_FOCUS = """let d = document, e;
for (;;) {
  e = d.activeElement;
  while (e && e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement;
  if (!e || !/^I?FRAME$/.test(e.tagName)) break;
  let inner = null;
  try { inner = e.contentDocument; } catch (_) {}
  if (!inner) return FAR;
  d = inner;
}"""
FIELD_SCRIPT = "(() => {" + _FOCUS.replace("FAR", "true") + """
  if (d.designMode === 'on') return true;
  if (!e) return false;
  if (e.isContentEditable) return true;
  if (e.tagName === 'INPUT' || e.tagName === 'TEXTAREA') return !e.readOnly && !e.disabled &&
    !/^(button|checkbox|color|file|hidden|image|radio|range|reset|submit)$/.test(e.tagName === 'INPUT' ? e.type : '');
  return e.tagName.includes('-') && !e.shadowRoot && !!customElements.get(e.tagName.toLowerCase());
})()"""
COPY_SCRIPT = "(() => {" + _FOCUS.replace("FAR", "{far: true}") + """
  let text = '';
  if (e && /^(INPUT|TEXTAREA)$/.test(e.tagName)) {
    if (e.type === 'password' || /password/i.test(e.autocomplete || '')) return {text: ''};
    try { text = e.value.slice(e.selectionStart, e.selectionStart === null ? 0 : e.selectionEnd); } catch (_) {}
  }
  text = text || String(d.defaultView.getSelection() || '');
  return text.length > LIMIT ? {long: true} : {text, here: document.hasFocus()};
})()""".replace("LIMIT", str(COPY_LIMIT))


class TooLong(Exception):
    pass


def read_action(message: dict[str, Any]) -> dict[str, Any] | None:
    """The action in a checked form, or None when it makes no sense."""
    kind, act = message.get("type"), message.get("act")
    mods = number(message.get("mods")) or 0
    action: dict[str, Any] = {"kind": kind, "act": act, "modifiers": int(mods) & 15}
    if kind == "copy":
        return {**action, "cut": message.get("cut") is True}
    if kind == "write":
        text, erase = message.get("text", ""), number(message.get("erase", 0))
        if not isinstance(text, str) or erase is None or erase < 0:
            return None
        if len(text) > WRITE_LIMIT or erase > ERASE_LIMIT:
            raise TooLong
        return {**action, "text": text, "erase": int(erase)} if text or erase else None
    if kind == "key":
        key, code, vk = message.get("key"), message.get("code"), number(message.get("vk"))
        if act not in ("down", "up") or not isinstance(key, str) or not 0 < len(key) <= KEY_LETTERS or not isinstance(code, str):
            return None
        return {**action, "key": key, "code": code[:KEY_LETTERS], "vk": int(vk or 0) & 0xFFFF, "edit": EDITS.get(str(message.get("edit")))}
    if kind == "touch":
        points = message.get("points")
        if act not in ("start", "move", "end") or not isinstance(points, list):
            return None
        places = [_place(p) for p in points[:TOUCH_LIMIT] if isinstance(p, dict)] if act != "end" else []
        if None in places or (act != "end" and not places):
            return None
        return {**action, "points": places}
    place = _place(message)
    if place is None:
        return None
    if kind == "scroll":
        dx, dy = number(message.get("dx")), number(message.get("dy"))
        return None if dx is None or dy is None else {**action, "at": place, "dx": dx, "dy": dy}
    button, clicks = message.get("button", "left"), number(message.get("clicks"))
    if kind != "pointer" or act not in ("down", "up", "move") or button not in BUTTONS:
        return None
    return {**action, "at": place, "button": button, "held": message.get("held") is True, "clicks": min(3, max(1, int(clicks or 1)))}


def _place(value: dict[str, Any]) -> tuple[float, float] | None:
    x, y = number(value.get("x")), number(value.get("y"))
    return None if x is None or y is None or x < 0 or y < 0 else (x, y)


class Lane:
    """Carries actions to one page, strictly one after another."""

    def __init__(self, send: Callable[..., asyncio.Future], size: Callable[[], tuple[int, int, int]],
                 touched: Callable[[], None], copied: Callable[[bool], Any]) -> None:
        self._send, self._size, self._touched, self._copied = send, size, touched, copied
        self._queue: collections.deque[dict[str, Any]] = collections.deque()
        self._ready = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._drag: dict | None = None
        self._entered = False
        self._task = asyncio.create_task(self._run())

    def close(self) -> None:
        self._task.cancel()
        self._idle.set()

    def forget(self) -> None:
        """What was meant for the old page must not land on the next one."""
        self._queue.clear()

    async def drained(self, limit: float) -> None:
        try:
            await asyncio.wait_for(self._idle.wait(), limit)
        except asyncio.TimeoutError:
            pass

    def dragging(self, data: dict) -> None:
        """The page started a real drag; moves become drag events until the button is let go."""
        self._drag, self._entered = data, False

    def push(self, action: dict[str, Any]) -> None:
        last = self._queue[-1] if self._queue else None
        if last and last["kind"] == action["kind"] and last["modifiers"] == action["modifiers"]:
            if action["act"] == last["act"] == "move" and last.get("held") == action.get("held"):
                self._queue[-1] = action
                return
            if action["kind"] == "scroll":
                self._queue[-1] = {**action, "dx": last["dx"] + action["dx"], "dy": last["dy"] + action["dy"]}
                return
        if len(self._queue) < LANE_LIMIT:
            self._queue.append(action)
            self._idle.clear()
            self._ready.set()

    async def _run(self) -> None:
        while True:
            await self._ready.wait()
            while self._queue:
                action = self._queue.popleft()
                try:
                    await getattr(self, "_" + action["kind"])(action)
                except Exception:
                    pass  # the page went away under the action
            self._ready.clear()
            self._idle.set()

    async def _done(self, future: asyncio.Future, limit: float = ANSWER_SECONDS) -> None:
        await asyncio.wait({future}, timeout=limit)

    def _within(self, at: tuple[float, float]) -> dict[str, float]:
        width, height, _ = self._size()
        return {"x": min(at[0], width), "y": min(at[1], height)}

    async def _pointer(self, action: dict[str, Any]) -> None:
        act, params = action["act"], {**self._within(action["at"]), "modifiers": action["modifiers"]}
        if self._drag and act != "down":
            if not self._entered:
                self._entered = True
                self._send("Input.dispatchDragEvent", {"type": "dragEnter", "data": self._drag, **params})
            over = self._send("Input.dispatchDragEvent", {"type": "dragOver", "data": self._drag, **params})
            if act == "up":
                over = self._send("Input.dispatchDragEvent", {"type": "drop", "data": self._drag, **params})
                self._drag = None
            return await self._done(over)
        button = action["button"]
        if act == "move":
            params.update(type="mouseMoved", button=button if action["held"] else "none", buttons=BUTTONS[button] if action["held"] else 0)
        else:
            params.update(type="mousePressed" if act == "down" else "mouseReleased", button=button,
                          buttons=BUTTONS[button] if act == "down" else 0, clickCount=action["clicks"])
        await self._done(self._send("Input.dispatchMouseEvent", params))
        if act == "up":
            self._touched()

    async def _scroll(self, action: dict[str, Any]) -> None:
        # The answer to a wheel can be withheld until the scroll animation ends.
        await self._done(self._send("Input.dispatchMouseEvent", {
            "type": "mouseWheel", **self._within(action["at"]), "deltaX": action["dx"], "deltaY": action["dy"], "modifiers": action["modifiers"]}), 0.1)

    async def _touch(self, action: dict[str, Any]) -> None:
        points = [{**self._within(p), "id": i} for i, p in enumerate(action["points"])]
        await self._done(self._send("Input.dispatchTouchEvent", {
            "type": "touch" + action["act"].capitalize(), "touchPoints": points, "modifiers": action["modifiers"]}))
        if action["act"] == "end":
            self._touched()

    async def _key(self, action: dict[str, Any]) -> None:
        await self._done(self._press(action["act"], action["key"], action["code"], action["vk"], action["modifiers"], action["edit"]))
        if action["act"] == "up":
            self._touched()

    def _press(self, act: str, key: str, code: str, vk: int, modifiers: int = 0, edit: str | None = None) -> asyncio.Future:
        params: dict[str, Any] = {"type": "keyUp", "key": key, "code": code, "windowsVirtualKeyCode": vk, "modifiers": modifiers}
        if act == "down":
            # Enter submits a form only when it carries its character.
            text = "\r" if key == "Enter" else key if len(key) == 1 and not modifiers & 7 else ""
            params["type"] = "keyDown" if text else "rawKeyDown"
            if text:
                params.update(text=text, unmodifiedText=text)
            if edit:
                params["commands"] = [edit]
        return self._send("Input.dispatchKeyEvent", params)

    async def _write(self, action: dict[str, Any]) -> None:
        last = None
        for _ in range(action["erase"]):
            self._press("down", "Backspace", "Backspace", 8)
            last = self._press("up", "Backspace", "Backspace", 8)
        if last:
            await self._done(last)
        if action["text"]:
            await self._done(self._send("Input.insertText", {"text": action["text"]}))

    async def _copy(self, action: dict[str, Any]) -> None:
        if await self._copied(action["cut"]) and action["cut"]:
            control = 4 if sys.platform == "darwin" else 2
            self._press("down", "x", "KeyX", 88, control, "cut")
            await self._done(self._press("up", "x", "KeyX", 88, control))
