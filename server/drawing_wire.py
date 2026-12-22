"""Wire format for drawing pictures through a ChatGPT plan.

Two pure halves: building the body of a Responses API call that must end in
the built-in ``image_generation`` tool, and reading the picture (or the reason
there is none) out of the event stream that comes back. HTTP, sign-in and
saving files belong to the caller. Nothing here keeps state between calls.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterable, Callable, Sequence
from typing import Any

DRAWING_BRIEF = (
    'Every request in this conversation is a job that ends in a picture: either '
    'draw a new one, or edit or build on the reference images attached to the '
    'message. Do the job by calling the built-in image_generation tool. '
    'Never send a written reply in place of the picture.'
)

_DEFAULT_SHAPE = 'square'
_PIXELS = {
    'square': '1024x1024',
    'portrait': '1024x1536',
    'landscape': '1536x1024',
}

_DEFAULT_EFFORT = 'medium'
_EFFORTS = frozenset({'low', 'medium', 'high'})

_TOOL = 'image_generation'
_PICTURE_TYPE = 'image_generation_call'

_COMPLETED = 'response.completed'
_BROKEN = frozenset({'response.failed', 'response.incomplete', 'response.error', 'error'})

_DATA_FIELD = 'data:'
_END_MARK = '[DONE]'


# --- request ---------------------------------------------------------------


def _keyword(value: Any) -> str:
    """Normalize a user-supplied option; anything but text becomes ''."""
    return value.strip().lower() if isinstance(value, str) else ''


def frame_for(shape: Any) -> tuple[str, str]:
    """Return ``(shape name, pixel size)``, square when the shape is unknown."""
    name = _keyword(shape)
    if name not in _PIXELS:
        name = _DEFAULT_SHAPE
    return name, _PIXELS[name]


def effort_for(level: Any) -> str:
    """Return a quality level the service accepts, medium when unknown."""
    name = _keyword(level)
    return name if name in _EFFORTS else _DEFAULT_EFFORT


def drawing_request(
    prompt: str,
    size: str,
    quality: str,
    photos: Sequence[str] | None = None,
    *,
    host_model: str,
    image_model: str,
) -> dict[str, Any]:
    """Build a fresh request body; ``photos`` are data URLs, sent as given.

    ``host_model`` is the chat model that calls the tool, ``image_model`` the
    one that draws. Arguments are trusted: the caller has normalized them.
    """
    content: list[dict[str, Any]] = [{'type': 'input_text', 'text': prompt}]
    for photo in photos or ():
        content.append({'type': 'input_image', 'image_url': photo})

    return {
        'model': host_model,
        'store': False,
        'stream': True,
        'instructions': DRAWING_BRIEF,
        'input': [{'type': 'message', 'role': 'user', 'content': content}],
        'tools': [
            {
                'type': _TOOL,
                'model': image_model,
                'size': size,
                'quality': quality,
                # The saving side only handles PNG.
                'output_format': 'png',
                'background': 'opaque',
                'partial_images': 1,
            }
        ],
        # "required" leaves the chat model no way to answer in words only.
        'tool_choice': {
            'type': 'allowed_tools',
            'mode': 'required',
            'tools': [{'type': _TOOL}],
        },
    }


# --- response --------------------------------------------------------------


def finished_picture(event: Any) -> str | None:
    """Return the base64 text of the last finished picture inside ``event``.

    "Last" is the picture object that opens latest in the JSON text. Previews
    never match, since they carry neither the type nor the field looked for.
    """
    picture = None
    # Explicit stack instead of recursion, so nesting depth does not matter.
    # Children are pushed in reverse to be popped in document order.
    pending = [event]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            if node.get('type') == _PICTURE_TYPE:
                result = node.get('result')
                if isinstance(result, str) and result:
                    picture = result
            children = node.values()
        elif isinstance(node, list):
            children = node
        else:
            continue
        pending.extend(child for child in reversed(children) if isinstance(child, (dict, list)))
    return picture


def _payload(line: Any) -> str | None:
    """Return what follows ``data:`` on a stream line, None for other lines."""
    if not isinstance(line, str):
        return None
    line = line.strip()
    if not line.startswith(_DATA_FIELD):
        return None
    return line[len(_DATA_FIELD) :].strip()


def _event(payload: str) -> dict[str, Any] | None:
    """Decode one event, None when it is unreadable or not an object."""
    try:
        # ValueError covers bad JSON and over-long integers; RecursionError
        # is nesting too deep for the decoder.
        decoded = json.loads(payload)
    except (ValueError, RecursionError):
        return None
    return decoded if isinstance(decoded, dict) else None


def _wording(value: Any) -> str | None:
    """Turn an error value into text, None when it says nothing."""
    if isinstance(value, str):
        return value if value.strip() else None
    if not value:
        return None
    try:
        return str(value)
    except RecursionError:
        return None


def _failure_text(event: dict[str, Any], unfinished: Callable[[str], str]) -> str:
    """Find the service's own words for a failure, verbatim when it is text."""
    response = event.get('response')
    nested = response.get('error') if isinstance(response, dict) else None
    for error in (nested, event.get('error')):
        words = _wording(error.get('message') if isinstance(error, dict) else error)
        if words is not None:
            return words
    # The documented shape of the "error" event keeps the message on top.
    words = _wording(event.get('message'))
    if words is not None:
        return words
    return str(unfinished(event['type']))


async def follow_drawing(
    lines: AsyncIterable[str | None], unfinished: Callable[[str], str]
) -> tuple[str | None, str | None]:
    """Read the event stream; return ``(picture base64, error text)``.

    Either part may be None, and both may be set when a picture was finished
    before the stream broke. No line is requested past a closing signal: the
    connection may stay open for minutes sending only keep-alives. Errors
    raised by ``lines`` pass through, and closing it is the caller's job.
    """
    picture = None
    async for line in lines:
        payload = _payload(line)
        if payload is None:
            continue
        if payload == _END_MARK:
            break
        event = _event(payload)
        if event is None:
            continue

        kind = event.get('type')
        if not isinstance(kind, str):
            kind = ''
        if kind in _BROKEN:
            return picture, _failure_text(event, unfinished)
        picture = finished_picture(event) or picture
        if kind == _COMPLETED:
            break
    return picture, None
