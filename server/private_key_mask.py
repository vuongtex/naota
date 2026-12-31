"""Hides the values of the owner's private keys (private_keys.py) in any text.

A value is looked for as it stands and in the shapes a command can easily print it in: reversed,
base64 (at each of the three alignments), hex, percent-encoded, base32, escaped, as character codes.
The comparison runs on letters and digits only, ignoring case, so spaces, quotes, dashes or line
breaks put between the pieces do not hide it. Part of a value counts too, from RAW_WINDOW letters up.

What this cannot catch: pieces shorter than that with other letters in between, encryption, or a
home-made alphabet. private_keys.py says so to the model and docs say so to the owner.
"""

from __future__ import annotations

import base64
import html
import json
from urllib.parse import quote

RAW_WINDOW = 10  # shortest piece of the value itself that is hidden
ENCODED_WINDOW = 14  # the same for an encoded form, whose letters look like any other base64
CODES_WINDOW = 18  # and for character codes, which are digits only
LONG_VALUE = 400  # past this length only every n-th piece is learnt
MIN_VALUE = 8  # letters and digits a value needs before it can be hidden at all


def _plain(text: str) -> str:
    return ''.join(ch for ch in text.casefold() if ch.isalnum())


def _indexed(text: str) -> tuple[str, list[int]]:
    """Letters and digits of `text`, casefolded, with the place each one came from."""
    letters, places = [], []
    for at, ch in enumerate(text):
        if ch.isascii():
            if ch.isalnum():
                letters.append(ch.lower())
                places.append(at)
            continue
        for part in ch.casefold():
            if part.isalnum():
                letters.append(part)
                places.append(at)
    return ''.join(letters), places


def maskable(value: str) -> bool:
    return len(_plain(value)) >= MIN_VALUE


def _telling(piece: str) -> bool:
    """A fragment that is unlikely to be ordinary words: it has a digit or mixes cases."""
    if any(ch.isdigit() for ch in piece):
        return True
    return any(ch.isupper() for ch in piece) and any(ch.islower() for ch in piece)


def _base64_forms(raw: bytes) -> list[str]:
    forms = []
    for lead in range(3):
        coded = base64.b64encode(b'\0' * lead + raw).decode('ascii').rstrip('=')
        # Letters that also carry bits of the neighbours differ from text to text: drop them.
        start = (0, 2, 3)[lead]
        spill = (lead + len(raw)) % 3
        forms.append(coded[start : len(coded) - 1 if spill else None])
    return forms


def _forms(value: str) -> list[tuple[str, int]]:
    """(text as it could be printed, shortest piece that counts)."""
    raw = value.encode('utf-8', 'replace')
    wide = value.encode('utf-16-le', 'replace')  # what PowerShell's own base64 encodes
    out = [(value, RAW_WINDOW), (value[::-1], RAW_WINDOW)]
    encoded = _base64_forms(raw) + _base64_forms(wide) + _base64_forms(raw[::-1])
    encoded += [raw.hex(), raw[::-1].hex(), base64.b32encode(raw).decode('ascii').rstrip('=')[:-1]]
    encoded += [''.join(f'x{byte:02x}' for byte in raw), ''.join(f'u00{b:02x}' for b in raw)]
    out += [(form, ENCODED_WINDOW) for form in encoded]
    for escaped in (quote(value, safe=''), html.escape(value), json.dumps(value)[1:-1]):
        if _plain(escaped) != _plain(value):
            out.append((escaped, RAW_WINDOW))
    out.append((''.join(str(byte) for byte in raw), CODES_WINDOW))
    return out


class Masker:
    """`secrets` is a list of (name, value). Empty means every call returns its input at once."""

    def __init__(self, secrets):
        self._whole: dict[str, str] = {}  # the letters of a complete form -> key name
        self._pieces: dict[int, dict[str, str]] = {}  # window length -> piece -> key name
        for name, value in secrets:
            if value and maskable(value):
                self._learn(str(name), str(value))

    def __bool__(self) -> bool:
        return bool(self._whole)

    def _learn(self, name: str, value: str) -> None:
        for form, window in _forms(value):
            letters, places = _indexed(form)
            if len(letters) < MIN_VALUE:
                continue
            self._whole.setdefault(letters, name)
            table = self._pieces.setdefault(window, {})
            # A long value (a service account file) is sampled, or its table would fill the memory.
            step = min(window, 1 + len(letters) // LONG_VALUE)
            for start in range(0, len(letters) - window + 1, step):
                source = form[places[start] : places[start + window - 1] + 1]
                if _telling(source):
                    table.setdefault(letters[start : start + window], name)

    def _spans(self, letters: str) -> list[list]:
        found = []
        for window, table in self._pieces.items():
            for start in range(len(letters) - window + 1):
                name = table.get(letters[start : start + window])
                if name is not None:
                    found.append([start, start + window, name])
        for whole, name in self._whole.items():
            at = letters.find(whole)
            while at >= 0:
                found.append([at, at + len(whole), name])
                at = letters.find(whole, at + len(whole))
        found.sort(key=lambda span: (span[0], -span[1]))
        merged: list[list] = []
        for span in found:
            if merged and span[0] <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], span[1])
            else:
                merged.append(span)
        return merged

    def text(self, text):
        """`text` with every value replaced by its key's name. Anything but str comes back as is."""
        if not self._whole or not isinstance(text, str) or len(text) < MIN_VALUE:
            return text
        letters, places = _indexed(text)
        spans = self._spans(letters)
        if not spans:
            return text
        out, last = [], 0
        for start, end, name in spans:
            out += [text[last : places[start]], f'[{name} ••••]']
            last = places[end - 1] + 1
        return ''.join(out) + text[last:]

    def found_in(self, text: str) -> str:
        """Name of a key whose value is in `text`, or ''."""
        spans = self._spans(_indexed(text)[0]) if self._whole else []
        return spans[0][2] if spans else ''

    def data(self, value):
        """`text` applied to every string inside lists, tuples and dicts."""
        if not self._whole:
            return value
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {self.text(key): self.data(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return type(value)(self.data(item) for item in value) if type(value) in (list, tuple) else value
        return value

    def held(self, text: str) -> int:
        """How many characters at the end of a streamed `text` may be the start of a value. Even one
        letter counts: an answer can arrive letter by letter."""
        if not self._whole or not text:
            return 0
        letters, places = _indexed(text)
        start = len(letters)
        spans = self._spans(letters)
        if spans and spans[-1][1] == len(letters):
            start = spans[-1][0]
        for length in range(min(start, CODES_WINDOW), 0, -1):
            tail = letters[start - length : start]
            if any(tail in whole for whole in self._whole):
                start -= length
                break
        for first, last, _name in spans:
            if first < start < last:  # never cut a value in two
                start = first
        return len(text) - places[start] if start < len(letters) else 0
