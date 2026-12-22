"""vision_input.py: images ride inside the chat turn, so the model running a bot looks at them itself.

Decision: no second model writes a description for the bot. That used to be ChatGPT, which meant a
brain without ChatGPT had no eyes at all. Instead the photo is saved into the bot's brain (inbox/ or
attachments/, cleaned by media_gc after 30 days or 300 MB) and sent as image input in the SAME turn to
whichever model runs the bot. A model that cannot see gets a description from another connected brain
(borrowed_eyes.py), or the honest old label when no brain can look; it never guesses.

Inside Naota the neutral shape is the OpenAI Chat Completions content list, which six providers speak
natively (OpenAI, Gemini's OpenAI endpoint, Groq, Ollama, OpenAI-compatible, OpenRouter):
    [{"type": "text", "text": "..."}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}}]
Only the final user message of a turn carries images; history stays plain text, so later turns resend
nothing heavy. `to_anthropic`, `to_responses` and `split_last_images` convert for other shapes.

Standard library only, plus Pillow when installed (to shrink large photos). Without Pillow a photo
under the size cap is sent unchanged.
"""

from __future__ import annotations

import base64
import io
import json
import math
import re
from fractions import Fraction
from pathlib import Path

IMAGE_EXTS = ('.jpg', '.jpeg', '.png', '.webp', '.gif')
# Per turn: customers seldom send more, and every image costs real tokens.
MAX_IMAGES = 4
# Anthropic's recommended long side; going larger adds tokens, not accuracy.
MAX_SIDE = 1568
# Stays under Anthropic's 5 MB per image, which also matters when Pillow is missing.
MAX_RAW_BYTES = 4_500_000
# Files larger than this are never read into memory.
MAX_INPUT_BYTES = 25_000_000

# Providers whose bot path can carry images today. The other two CLI brains (Antigravity, Grok Build)
# accept a single prompt string with no image channel, so they get the honest label instead.
SUPPORTED = (
    'openai',
    'openrouter',
    'gemini',
    'groq',
    'deepseek',
    'ollama',
    'ollama-local',
    'openai-compat',
    'anthropic-api',
    'anthropic',
    'anthropic-compat',
    'openai-oauth',
    'anthropic-cli',
)

_MIME_BY_EXT = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.webp': 'image/webp',
    '.gif': 'image/gif',
}
_DATA_URL = re.compile(r'^data:(image/[\w.+-]+);base64,(.+)$', re.S)
_PASS_THROUGH_EXTS = ('.jpg', '.jpeg', '.png')
_TRANSPARENT_MODES = ('RGBA', 'LA', 'P')
_TEXT_PART_TYPES = ('text', 'input_text', 'output_text')
_EXIF_ORIENTATION = 0x0112
# Pillow's name of the move that puts a stored picture upright. Orientation 1 is upright already.
_UPRIGHT_MOVES = {
    2: 'FLIP_LEFT_RIGHT',
    3: 'ROTATE_180',
    4: 'FLIP_TOP_BOTTOM',
    5: 'TRANSPOSE',
    6: 'ROTATE_270',
    7: 'TRANSVERSE',
    8: 'ROTATE_90',
}


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode('ascii')


def _data_url_match(part):
    """Regex match of an `image_url` part's inline data URL, or None."""
    url = (part.get('image_url') or {}).get('url')
    return _DATA_URL.match(str(url or ''))


def _is_image_part(part) -> bool:
    return isinstance(part, dict) and part.get('type') == 'image_url'


def supported(prov: str) -> bool:
    """Whether this provider's bot path can send images.

    An unknown name ends up on the Anthropic API path in `_api_stream`, so an empty provider is
    treated as that one.
    """
    return str(prov or 'anthropic-api') in SUPPORTED


def is_image_path(p) -> bool:
    return Path(str(p or '')).suffix.lower() in IMAGE_EXTS


def _flatten_to_rgb(picture, image_module):
    """RGB copy of `picture`; transparent areas become white, as the chat app showed them."""
    if picture.mode in _TRANSPARENT_MODES:
        with_alpha = picture.convert('RGBA')
        canvas = image_module.new('RGB', with_alpha.size, (255, 255, 255))
        canvas.paste(with_alpha, mask=with_alpha.split()[3])
        return canvas
    if picture.mode != 'RGB':
        return picture.convert('RGB')
    return picture


def _upright_move(picture):
    """Name of the move a phone's EXIF orientation asks for, or None for an upright picture."""
    try:
        return _UPRIGHT_MOVES.get(picture.getexif().get(_EXIF_ORIENTATION))
    except Exception:  # noqa: BLE001 - damaged EXIF says nothing, the pixels are still good
        return None


def _open_first_frame(data: bytes, image_module):
    """(first frame of the picture the way it was taken, whether it had to be turned for that).

    Phones save the sensor picture as it is and note the turn in EXIF. A model reads only the pixels,
    so the turn is made here; a JPEG written from the result carries no orientation.
    """
    picture = image_module.open(io.BytesIO(data))
    picture.load()
    if getattr(picture, 'is_animated', False):
        # For a GIF the first frame is what a person would describe.
        picture.seek(0)
    move = _upright_move(picture)
    if move is None:
        return picture, False
    upright = _flatten_to_rgb(picture, image_module)
    return upright.transpose(image_module.Transpose[move]), True


def _scaled(picture, longest: int, image_module):
    width, height = picture.size
    factor = longest / float(max(width, height))
    new_size = (max(1, round(width * factor)), max(1, round(height * factor)))
    return picture.resize(new_size, image_module.LANCZOS)


def _jpeg_b64(picture, quality: int) -> str:
    sink = io.BytesIO()
    picture.save(sink, 'JPEG', quality=quality, optimize=True)
    return _b64(sink.getvalue())


def load(path):
    """(mime, base64) of one image file, shrunk to `MAX_SIDE` and re-encoded when Pillow is there.

    None when the file is missing, too large, or not an image Pillow can open.
    """
    file = Path(str(path or ''))
    try:
        size = file.stat().st_size
    except OSError:
        return None
    if not size or size > MAX_INPUT_BYTES or not is_image_path(file):
        return None
    raw = file.read_bytes()
    ext = file.suffix.lower()
    try:
        from PIL import Image
    except Exception:  # noqa: BLE001 - without Pillow, small files go out as they are
        if size > MAX_RAW_BYTES:
            return None
        return _MIME_BY_EXT.get(ext, 'image/jpeg'), _b64(raw)
    try:
        picture, turned = _open_first_frame(raw, Image)
        longest = max(picture.size)
        light = longest <= MAX_SIDE and size <= MAX_RAW_BYTES
        if light and not turned and ext in _PASS_THROUGH_EXTS:
            return _MIME_BY_EXT[ext], _b64(raw)
        if longest > MAX_SIDE:
            picture = _scaled(picture, MAX_SIDE, Image)
        # Logos and screenshots often carry transparency.
        picture = _flatten_to_rgb(picture, Image)
        return 'image/jpeg', _jpeg_b64(picture, 85)
    except Exception:  # noqa: BLE001 - what Pillow cannot read is not an image we can show
        return None


def user_parts(text: str, paths):
    """OpenAI-shape content for one user turn: the text, then up to `MAX_IMAGES` images.

    None when no image loads, so the caller keeps sending plain text.
    """
    loaded = []
    for candidate in list(paths or [])[:MAX_IMAGES]:
        image = load(candidate)
        if image:
            loaded.append(image)
    if not loaded:
        return None
    parts: list = [{'type': 'text', 'text': str(text or '')}]
    parts += [
        {'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{data}'}}
        for mime, data in loaded
    ]
    return parts


def content_text(content) -> str:
    """Plain text of a content value, be it a string or a list of parts."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return str(content or '')
    texts = [
        str(part.get('text') or '')
        for part in content
        if isinstance(part, dict) and part.get('type') in _TEXT_PART_TYPES
    ]
    return '\n'.join(texts).strip()


def _images_of(content) -> list[tuple[str, str]]:
    if not isinstance(content, list):
        return []
    found = []
    for part in content:
        if not _is_image_part(part):
            continue
        match = _data_url_match(part)
        if match:
            found.append((match.group(1), match.group(2)))
    return found


def has_images(messages) -> bool:
    for message in messages or []:
        if isinstance(message, dict) and _images_of(message.get('content')):
            return True
    return False


def split_last_images(messages) -> tuple[list, list[tuple[str, str]]]:
    """(messages with every content flattened to text, the turn's images).

    For engines that take one prompt string (Claude Code) and receive images alongside it.
    """
    images: list[tuple[str, str]] = []
    flattened = []
    for message in messages or []:
        content = message.get('content')
        if isinstance(content, list):
            images.extend(_images_of(content))
            message = dict(message, content=content_text(content))
        flattened.append(message)
    return flattened, images


def strip_images(messages) -> list:
    """The same messages without their images (text kept), for retrying after a model refuses them."""
    flattened, _ = split_last_images(messages)
    return flattened


def _anthropic_image(mime: str, data: str) -> dict:
    return {'type': 'image', 'source': {'type': 'base64', 'media_type': mime, 'data': data}}


def to_anthropic(content):
    """OpenAI-shape content to Anthropic Messages content; strings are returned untouched."""
    if not isinstance(content, list):
        return content
    images, texts = [], []
    for part in content:
        if not isinstance(part, dict):
            continue
        kind = part.get('type')
        if kind == 'text':
            texts.append({'type': 'text', 'text': str(part.get('text') or '')})
        elif kind == 'image_url':
            match = _data_url_match(part)
            if match:
                images.append(_anthropic_image(match.group(1), match.group(2)))
    # Anthropic reads images best when they come BEFORE the question.
    return images + texts


def anthropic_blocks(text: str, imgs: list[tuple[str, str]]) -> list:
    """Content blocks for a Claude Code turn: the images, then the prompt text."""
    blocks = [_anthropic_image(mime, data) for mime, data in imgs]
    blocks.append({'type': 'text', 'text': str(text or '')})
    return blocks


def to_responses(content, role: str = 'user') -> list:
    """OpenAI-shape content to Responses API items (ChatGPT plan, Codex backend)."""
    text_type = 'input_text' if role == 'user' else 'output_text'
    if not isinstance(content, list):
        return [{'type': text_type, 'text': str(content or '')}]
    converted = []
    for part in content:
        if not isinstance(part, dict):
            continue
        kind = part.get('type')
        if kind == 'text':
            converted.append({'type': text_type, 'text': str(part.get('text') or '')})
        elif kind == 'image_url' and role == 'user':
            url = str((part.get('image_url') or {}).get('url') or '')
            converted.append({'type': 'input_image', 'image_url': url})
    return converted


# Attachment markers written by the channel gateways
# Telegram, Zalo Bot, Slack and WhatsApp save a file and add one line to the text, such as
# "[Người dùng gửi ảnh qua Telegram, gateway đã tải về: <path>]". In the owner's own chat that line
# helps (a CLI engine opens the path). For a bot talking to a stranger it is wrong twice: the model has
# no tools to open it, and the line exposes a server path the model may repeat.
_MARKER = re.compile(
    r'\[(?:Người dùng|The user|User) (?:gửi|sent)[^\]\n]*?(?:đã tải về|downloaded(?: to)?):\s*([^\]\n]+?)\]'
)


def take_image_markers(text: str, root=None) -> tuple[str, list[str]]:
    """(text without the image download markers, the image paths).

    Only image files count, and with `root` only files inside it (a bot may never be shown a file
    outside its own brain). Markers for other files (a PDF...) stay in the text.
    """
    collected: list[str] = []
    boundary = Path(str(root)).resolve() if root else None

    def replace(match):
        candidate = Path(match.group(1).strip())
        if not is_image_path(candidate):
            return match.group(0)
        try:
            resolved = candidate.resolve()
            if boundary is not None and boundary not in resolved.parents:
                return match.group(0)
        except OSError:
            return match.group(0)
        collected.append(str(resolved))
        return ''

    cleaned = _MARKER.sub(replace, str(text or ''))
    return cleaned.strip(), collected


# Images the owner drops or pastes into the dashboard chat
# The dashboard puts uploads ahead of the typed text as
# "[File đính kèm để ĐỌC (đường dẫn):\n- <path>\n...]" (dashboard/app.js `tinDocFile`). A CLI engine
# opens those paths with its own tools. An API engine only had `naota_describe_image`, which looked
# through the signed-in ChatGPT plan and only inside the brain, while uploads live outside it, so on
# an API key a pasted screenshot was never seen. The customer-bot rule applies here as well: the image
# travels in the turn and the model running it looks.
_UPLOAD_BLOCK = re.compile(r'\[File đính kèm để ĐỌC \(đường dẫn\):\n((?:- [^\n]+\n?)+)')

# Read by the model, hence English (docs/quy-uoc-dev.md). The path stays in the text so a reply can
# still embed or save the file.
UPLOAD_IMAGE_NOTE = (
    '[The attached image(s) above are included in this message: look at them directly. No tool is '
    'needed to see them.]'
)
UPLOAD_IMAGE_DROPPED = (
    '[This model did not accept image input, so the attached image(s) were removed from this '
    'message. Tell the user plainly that this model cannot see images and suggest a model that can; '
    'never describe an image you have not seen.]'
)


def _permitted(allowed, path: str) -> bool:
    if allowed is None:
        return True
    try:
        return bool(allowed(path))
    except Exception:  # noqa: BLE001 - a failing check means the file is not sent
        return False


def upload_image_paths(text, allowed=None) -> list[str]:
    """Image paths from the dashboard upload block of `text`, in order, `MAX_IMAGES` at most.

    `allowed(path)` must accept each one; the caller passes the hub's own-upload check, so a turn
    only ever sends its own uploads.
    """
    picked: list[str] = []
    for block in _UPLOAD_BLOCK.finditer(str(text or '')):
        for line in block.group(1).splitlines():
            path = line[2:].strip() if line.startswith('- ') else ''
            if not path or not is_image_path(path) or not _permitted(allowed, path):
                continue
            if path not in picked:
                picked.append(path)
    return picked[:MAX_IMAGES]


def attach_upload_images(messages, allowed=None) -> tuple[list, bool]:
    """(messages, whether images were attached).

    When the LAST message is the user's plain text with an upload block, it becomes text plus image
    parts. Anything else, and the case where no image loads, comes back unchanged.
    """
    history = list(messages or [])
    if not history:
        return history, False
    last = history[-1]
    if not isinstance(last, dict) or last.get('role') != 'user':
        return history, False
    typed = last.get('content')
    if not isinstance(typed, str):
        return history, False
    paths = upload_image_paths(typed, allowed)
    if not paths:
        return history, False
    parts = user_parts(f'{typed}\n\n{UPLOAD_IMAGE_NOTE}', paths)
    if not parts:
        return history, False
    history[-1] = dict(last, content=parts)
    return history, True


def drop_upload_images(messages) -> list:
    """Retry after a model refused images: images removed and their note swapped for one saying so."""
    cleaned = strip_images(messages)
    if not cleaned:
        return cleaned
    last = cleaned[-1]
    if isinstance(last, dict) and isinstance(last.get('content'), str):
        swapped = last['content'].replace(UPLOAD_IMAGE_NOTE, UPLOAD_IMAGE_DROPPED)
        cleaned[-1] = dict(last, content=swapped)
    return cleaned


# Size errors: telling "your photo is too heavy" apart from every other refusal
# The text of a provider error is outside data of any length and any wording, so it is read the way a
# person reads it: cut once into words, amounts and punctuation, then walked from left to right,
# keeping track of what each complaint is about. Every step looks at a fixed number of tokens around
# it, so the work grows with the length of the text and nothing else.
_ERROR_TOKEN = re.compile(
    r'(?P<number>\d+(?:[.,]+\d+)*)'
    r'|(?P<word>[^\W\d_]+)'
    r'|(?P<mark>(?P<sign>[;!?\n,:=()/<>])(?P=sign)*|\.(?=\s|$))'
)
_CAMEL_HUMP = re.compile(r'(?<=[a-z])(?=[A-Z])')
_HTTP_STATUS = re.compile(r'[1-5][0-9]{2}')
_WORD, _NUMBER, _MARK, _AMOUNT = 'word', 'number', 'mark', 'amount'

# K, M and G are powers of 1024 here. Providers that mean powers of 1000 are covered where the cap
# is used (see `_room_under`).
_UNIT_BYTES = {
    unit: 1024**power
    for power, units in enumerate(
        (
            'byte bytes',
            'kb kib kilobyte kilobytes',
            'mb mib megabyte megabytes',
            'gb gib gigabyte gigabytes',
        )
    )
    for unit in units.split()
}
# A dense picture at the smallest side and quality we go down to was measured at 54 KB of base64.
# A figure under 48 KiB leaves no room for one, so it is a header or field size; over 1 GiB it is a
# disk or memory figure. Neither can be the cap a photo ran into.
_SMALLEST_CAP = 48 * 1024
_LARGEST_CAP = 1024**3
# No believable amount needs more characters. It also keeps a run of 100,000 digits away from int().
_LONGEST_NUMBER = 24

# What a complaint can be about. The request in general is the vaguest: "request too large" is also
# how providers say "too many tokens".
_REQUEST, _CARRIER, _REPLY = 'request', 'carrier', 'reply'
_REQUEST_WORDS = frozenset('request message input content'.split())
# Things that only travel towards the provider.
_SENT_THINGS = frozenset(
    'image images img picture pictures photo photos upload uploads file files attachment'.split()
)
# Both directions have one of these: "response body" belongs to the reply, "body" alone to us.
_BODY_WORDS = frozenset('body bodies payload payloads entity'.split())
_REPLY_WORDS = frozenset('response responses reply replies output completion'.split())
# "tool response", "function output": results that we send back to the model.
_REPLY_WE_SEND = frozenset('tool tools function functions'.split())

_TOO_LARGE, _TOO_LONG, _EXCEEDS, _MENTIONS = 'too large', 'too long', 'exceeds', 'mentions'
_HEAVY_WORDS = frozenset('large big heavy huge'.split())
_EXCEED_WORDS = frozenset(
    'exceed exceeds exceeded exceeding surpass surpasses surpassed oversize oversized'.split()
)
_COMPARING_WORDS = frozenset('over above beyond past larger bigger heavier greater'.split())
_LIMIT_NOUNS = frozenset(
    'limit limits max maximum cap quota ceiling allowed permitted allowance threshold'.split()
)
# Limits a lighter photo does not cure.
_TOKEN_OR_RATE_WORDS = frozenset(
    'token tokens tpm tpd rpm rpd context rate minute throttled throttling'.split()
)
# "The number of images exceeds ...", "request deadline exceeded": a limit, but not one of bytes.
_OTHER_MEASURES = frozenset(
    'number count time timeout deadline duration seconds retries'.split()
)
# With one of these, a byte limit that nobody says was passed is only advice or a server matter.
_OTHER_TROUBLE = frozenset('unsupported format formats mime memory disk storage'.split())

# Whether an amount is the limit or what was sent, judged by the words around it.
_LIMIT, _SENT = 'limit', 'sent'
_LIMIT_BEFORE = (
    _LIMIT_NOUNS
    | _EXCEED_WORDS
    | _COMPARING_WORDS
    | frozenset('than most below under within only > <'.split())
    | frozenset('limited capped allows accepts permits'.split())
)
_LIMIT_AFTER = _LIMIT_NOUNS | {'most', 'less', 'smaller'}
_SENT_WORDS = frozenset(
    'sent got received uploaded requested actual used weighs least min minimum'.split()
)

_LINKING_WORDS = frozenset('is are was were'.split())
_JOINING_WORDS = frozenset('and but while whereas'.split())
_SENTENCE_ENDS = frozenset(';!?\n.')
_TIME_UNITS = frozenset('s sec second min minute h hour day'.split())
# Words that may stand between a subject named earlier and the complaint about it: "the photo, which
# is far too large". Any other word there is a subject of its own, as in "request: temperature too
# large".
_FILLER_WORDS = (
    _LINKING_WORDS
    | _LIMIT_BEFORE
    | _SENT_WORDS
    | _HEAVY_WORDS
    | frozenset(
        'it its this that which the a an your our of in at to by be has have too far much way '
        'please keep size sizes weight dimensions total http'.split()
    )
)


def _grouped(text: str, separator: str) -> str | None:
    """Digits of `text` when `separator` cuts it into proper thousands groups, else None."""
    first, *rest = text.split(separator)
    if 1 <= len(first) <= 3 and rest and all(len(group) == 3 for group in rest):
        digits = first + ''.join(rest)
        return digits if digits.isdecimal() else None
    return None


def _amount_bytes(number: str, unit: int) -> int:
    """Bytes of a written amount; 0 when it is malformed or cannot be a request cap."""
    if not number or len(number) > _LONGEST_NUMBER or not number.isascii():
        return 0
    last_dot, last_comma = number.rfind('.'), number.rfind(',')
    decimal_mark = '.' if last_dot > last_comma else ','
    whole, _, fraction = number.rpartition(decimal_mark)
    thousands = _grouped(number, decimal_mark)
    if last_dot < 0 and last_comma < 0:
        readings = [number]
    elif last_dot >= 0 and last_comma >= 0:
        # Two kinds of separator: the last one is the decimal mark.
        digits = _grouped(whole, ',' if decimal_mark == '.' else '.')
        readings = [f'{digits}.{fraction}'] if digits else []
    elif decimal_mark in whole:
        readings = [thousands]
    elif thousands is None or whole.startswith('0'):
        readings = [f'{whole}.{fraction}']
    elif decimal_mark == ',' or unit == 1:
        readings = [thousands]
    else:
        # "30.000MB" is how programs print 30 MB, but "20.100 KB" cannot be 20.1 KB.
        readings = [f'{whole}.{fraction}', thousands]
    for reading in readings:
        size = int(Fraction(reading) * unit) if reading else 0
        if _SMALLEST_CAP <= size <= _LARGEST_CAP:
            return size
    return 0


def _error_tokens(text: str) -> list[tuple]:
    """`text` as (kind, value) pairs: lower-case words, numbers, punctuation, amounts in bytes."""
    # Errors often arrive as escaped JSON, where "\nLimit" would otherwise read as "nlimit".
    text = text.replace('\\n', '\n').replace('\\r', ' ').replace('\\t', ' ')
    tokens: list[tuple] = []
    last_end = 0
    for match in _ERROR_TOKEN.finditer(text):
        kind, value, start = match.lastgroup, match.group(), match.start()
        last_kind = tokens[-1][0] if tokens else None
        if kind == _NUMBER:
            # The tail of something longer ("5e10", ".5") is not a number of its own.
            glued = start == last_end and last_kind == _WORD
            tokens.append((_NUMBER, '' if glued or text[start - 1 : start] == '.' else value))
        elif kind == _MARK:
            tokens.append((_MARK, value[0]))
        else:
            word = value.lower()
            unit = _UNIT_BYTES.get(word)
            if unit and last_kind == _NUMBER and not text[last_end:start].strip():
                tokens[-1] = (_AMOUNT, _amount_bytes(tokens[-1][1], unit))
            elif word == value or value.isupper():
                tokens.append((_WORD, word))
            else:
                # "PayloadTooLarge" carries three words.
                tokens += [(_WORD, hump.lower()) for hump in _CAMEL_HUMP.split(value)]
            if (
                word in _TIME_UNITS
                and _value_at(tokens, len(tokens) - 2) in ('/', 'per')
                and _kind_at(tokens, len(tokens) - 3) == _AMOUNT
            ):
                tokens[-3] = (_NUMBER, '')  # "10 MB per minute" is a speed, not a size
        last_end = match.end()
    return tokens


def _kind_at(tokens, index: int):
    return tokens[index][0] if 0 <= index < len(tokens) else None


def _value_at(tokens, index: int):
    return tokens[index][1] if 0 <= index < len(tokens) else ''


def _ends_phrase(value) -> bool:
    return value == ',' or value in _SENTENCE_ENDS or value in _JOINING_WORDS


def _role_from_word_after(tokens, index: int):
    """What the word at `index` says about an amount standing before it."""
    word, following = _value_at(tokens, index), index + 1
    if word == 'exceeded':
        # "7 MB exceeded the limit", but "limit of 5 MB exceeded".
        if _value_at(tokens, following) in ('the', 'limit', 'max', 'maximum'):
            return _SENT
        return _SENT if _kind_at(tokens, following) == _AMOUNT else None
    if word in _EXCEED_WORDS or word in _COMPARING_WORDS:
        return _SENT
    role = _LIMIT if word in _LIMIT_AFTER else _SENT if word in _SENT_WORDS else None
    if role and _value_at(tokens, following) in (':', '=', 'is', 'of'):
        following += 1
    # In "sent 7 MB limit 4 MB" the word "limit" introduces the NEXT amount.
    return None if _kind_at(tokens, following) == _AMOUNT else role


def _amount_role(tokens, index: int, cue_before):
    """Limit, sent, or None when the wording around the amount at `index` does not tell."""
    before = _value_at(tokens, index - 1)
    if before == 'by':  # "over the limit by 2 MB"
        return _SENT
    if before == 'to':  # "up to", "limited to"
        return _LIMIT
    if _value_at(tokens, index + 1) == '>' and (
        _value_at(tokens, index + 2) == '=' or _kind_at(tokens, index + 2) == _AMOUNT
    ):
        return _SENT
    nearest = index + 1
    if _value_at(tokens, nearest) in _LINKING_WORDS:
        nearest += 1
    # Stops at the next amount, so no token is looked at for two amounts.
    for position in range(index + 1, len(tokens)):
        kind, value = tokens[position]
        if kind == _AMOUNT or value == '(' or _ends_phrase(value):
            break
        role = _role_from_word_after(tokens, position)
        if role:
            # Right behind the amount it wins ("quota: 7 MB sent"), further away it fills a gap.
            return role if position <= nearest or not cue_before else cue_before
    return cue_before


def _subject_at(tokens, index: int, current):
    """The subject named by the word at `index`, or None when it names none."""
    word = tokens[index][1]
    before = _value_at(tokens, index - 1)
    if before == 'per' and word not in _REPLY_WORDS:
        return None  # "4 MB per picture" says what the limit is counted by
    if word in _SENT_THINGS:
        return _CARRIER
    if word in _BODY_WORDS or (word == 'content' and _value_at(tokens, index + 1) == 'length'):
        return _REPLY if current == _REPLY else _CARRIER
    if word in _REPLY_WORDS:
        if before in _REPLY_WE_SEND:
            return _CARRIER
        if before in ('/', 'or', 'and') and _value_at(tokens, index - 2) in _REQUEST_WORDS:
            return _REQUEST  # a limit shared by both directions
        if before == 'error' or _value_at(tokens, index + 1) in ('status', 'code'):
            return None  # "error response", "response code": how the error came, not its topic
        return None if _kind_at(tokens, index + 1) == _NUMBER else _REPLY
    if word in _REQUEST_WORDS:
        of_the_reply = current == _REPLY and any(
            _value_at(tokens, index - back) in ('to', 'for', 'of') for back in (1, 2, 3)
        )
        return _REPLY if of_the_reply else _REQUEST
    return None


def _complaint_at(tokens, index: int):
    """The complaint that starts at the word at `index`, or None."""
    word, following = tokens[index][1], _value_at(tokens, index + 1)
    if word == 'too':
        if following in _HEAVY_WORDS:
            return _TOO_LARGE
        return _TOO_LONG if following == 'long' else None
    if word in _EXCEED_WORDS:
        return _EXCEEDS
    if word in _COMPARING_WORDS:
        # "over your limit", "larger than": on its own such a word says nothing ("sent over HTTP").
        for ahead in (1, 2, 3):
            value = _value_at(tokens, index + ahead)
            if value == 'than' or value in _LIMIT_NOUNS:
                return _EXCEEDS
    return None


def _counts_things(tokens, index: int) -> bool:
    """Whether the word at `index` is about how MANY things there are: "maximum of 20 images"."""
    if tokens[index][1] in _OTHER_MEASURES:
        return True
    if tokens[index][1] == 'many':
        return _value_at(tokens, index - 1) == 'too'
    if tokens[index][1] not in _SENT_THINGS or _kind_at(tokens, index - 1) != _NUMBER:
        return False
    before = _value_at(tokens, index - 2)
    if before == 'of':
        before = _value_at(tokens, index - 3)
    return before == 'most' or before in _LIMIT_NOUNS


class _ErrorReading:
    """What an error text says, collected in one walk over its tokens.

    The text is read phrase by phrase (cut at commas, colons, "and" and sentence ends). A complaint
    is about the last subject named before it in its phrase, else the first one named after it, else
    the subject of the phrase before, as long as the sentence goes on.
    """

    def __init__(self, text: str):
        self.outright = False  # a body or a picture is called too large
        self.vague = False  # the request passed a limit that may or may not be bytes
        self.reply_too_large = False
        self.amounts: list[tuple] = []  # (bytes, role, subject)
        tokens = _error_tokens(text)
        words = {value for kind, value in tokens if kind == _WORD}
        self.tokens_or_rate = not words.isdisjoint(_TOKEN_OR_RATE_WORDS) or any(
            value == 'requests'
            and (_value_at(tokens, at - 1) == 'many' or _value_at(tokens, at + 1) == 'per')
            for at, (_, value) in enumerate(tokens)
        )
        self.other_trouble = not words.isdisjoint(_OTHER_TROUBLE)
        # The first number that looks like an HTTP status is the status.
        numbers = (value for kind, value in tokens if kind == _NUMBER)
        self.status = next(filter(_HTTP_STATUS.fullmatch, numbers), '')
        self._walk(tokens)

    def _walk(self, tokens) -> None:
        inherited = None  # subject of the phrase before
        after_reply = False  # that phrase ended in "response:", so a bare "body" is the reply's
        cue = None  # what the last limit or sent word promised about the next amount
        subject = first_subject = None
        foreign = False  # the phrase named something that is none of our subjects
        other_measure = False
        findings: list[tuple] = []  # (complaint, subject so far, foreign so far, bytes, role)
        for index, (kind, value) in enumerate(tokens):
            if kind == _NUMBER:
                continue
            if kind == _AMOUNT:
                if value:
                    role = _amount_role(tokens, index, cue)
                    findings.append((_MENTIONS, subject, foreign, value, role))
                cue = None
                continue
            if value == ':' or _ends_phrase(value):
                self._settle(findings, first_subject, inherited, other_measure)
                sentence_goes_on = value not in _SENTENCE_ENDS and not other_measure
                inherited = (subject or inherited) if sentence_goes_on else None
                after_reply = (
                    value == ':'
                    and subject == _REPLY
                    and _value_at(tokens, index - 1) in _REPLY_WORDS
                )
                if value != ':':  # "the limit: 5 MB" is still one statement
                    cue = None
                subject = first_subject = None
                foreign = other_measure = False
                findings = []
                continue
            if value in _LIMIT_BEFORE:
                cue = _LIMIT
            elif value in _SENT_WORDS:
                cue = _SENT
            if kind == _MARK:
                continue
            named = _subject_at(tokens, index, subject or (_REPLY if after_reply else None))
            complaint = None if named else _complaint_at(tokens, index)
            if _counts_things(tokens, index):
                other_measure = True
            if named:
                subject = named
                first_subject = first_subject or named
            elif complaint:
                blamed = subject
                if complaint == _TOO_LARGE:
                    if not blamed and index + 2 < len(tokens):  # "a too large body"
                        blamed = _subject_at(tokens, index + 2, None)
                    cue = _SENT  # "photo too large: 7 MB"
                findings.append((complaint, blamed, foreign, 0, None))
            elif value not in _FILLER_WORDS and value not in _OTHER_MEASURES:
                foreign = True
        self._settle(findings, first_subject, inherited, other_measure)

    def _settle(self, findings, first_subject, inherited, other_measure) -> None:
        """Give each finding of a finished phrase its subject and note what follows from it."""
        for complaint, subject, foreign, size, role in findings:
            if not subject and not foreign:
                subject = first_subject or inherited
            if complaint == _MENTIONS:
                self.amounts.append((size, role, subject or first_subject))
            elif not subject or (complaint == _EXCEEDS and other_measure):
                continue
            elif complaint == _TOO_LONG and subject == _REQUEST:
                continue  # an input that is too LONG has too many tokens
            elif subject == _REPLY:
                self.reply_too_large = True
            elif complaint == _TOO_LARGE and subject == _CARRIER:
                self.outright = True
            else:
                self.vague = True

    def blames_request_size(self) -> bool:
        if self.outright:
            return True
        limited = {subject for _, role, subject in self.amounts if role == _LIMIT}
        reply_blamed = self.reply_too_large or _REPLY in limited
        # A byte limit counts when it is ours, or nobody's while the reply is not in question.
        ours_limited = bool(limited & {_REQUEST, _CARRIER})
        bytes_limited = ours_limited or (None in limited and not reply_blamed)
        if bytes_limited and (self.vague or not self.other_trouble):
            return True
        refused = self.vague or (self.status == '413' and not reply_blamed)
        return refused and not self.tokens_or_rate


def _error_reading(text) -> _ErrorReading:
    return _ErrorReading('' if text is None else str(text))


def is_size_error(text) -> bool:
    """Whether a provider error blames the weight (or pixel size) of the request or a photo in it.

    Such a model can see and only needs a lighter upload. Token, context and rate limits are not
    cured by that, and neither is a reply of the provider that grew too large.
    """
    return _error_reading(text).blames_request_size()


def stated_request_cap(text):
    """How many bytes a resend may weigh according to the provider's error; None when it is silent.

    `shrink_images` aims under this figure. An amount worded as a limit is trusted first, the lowest
    if there are several. Failing that, the lowest amount whose role is unclear is the safe guess;
    what was sent, and anything about the provider's reply, never counts.
    """
    ours = [(size, role) for size, role, who in _error_reading(text).amounts if who != _REPLY]
    limits = [size for size, role in ours if role == _LIMIT]
    return min(limits or [size for size, role in ours if role is None], default=None)


# Shrinking: the same turn with lighter photos
# Everything is measured, nothing guessed: the messages are serialized once to learn what all but
# the pictures costs, the rest of the cap is the budget, and each photo gets the most readable JPEG
# that fits its part of it.
_JPEG_URL_PREFIX = 'data:image/jpeg;base64,'
# Below this many base64 characters a picture is an icon: nothing to gain, much to lose.
_ICON_CHARS = 16 * 1024
# Under 384 px on the long side a receipt cannot be read any more.
_MIN_SIDE = 384
# The provider's body also carries the model name, settings and tool definitions, tens of KB that
# are not seen here. Under a very small cap that would eat everything, and a server with such a cap
# is not one that gets long tool lists, so a share of the cap bounds the reserve.
_UNSEEN_BODY_BYTES = 80 * 1024
_UNSEEN_BODY_SHARE = 0.2
# Pictures that lose less than a tenth would most likely meet the same refusal.
_LEAST_SAVING = 0.1
# No usable cap: the figures providers use lie a factor of two to two and a half apart (4 or 5, 10,
# 20 MB), so a third of the weight gets under the next lower one with something to spare.
_BLIND_TARGET = 1 / 3

# Quality 85 is what `load` uses. Under 60 letters start to blur, so size gives way first; 30 is the
# last resort at the smallest size.
_BEST_QUALITY, _CLEAR_QUALITY, _LOWEST_QUALITY = 85, 60, 30
_QUALITY_STEP = 5
# One step takes 6% off each side, about 12% off the bytes: fine enough to use a budget well.
_SIDE_STEP = 0.94


def _image_parts(messages):
    """(message index, part index, mime, base64 text) of every inline picture, in order."""
    for message_index, message in enumerate(messages or []):
        content = message.get('content') if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for part_index, part in enumerate(content):
            if not _is_image_part(part) or not isinstance(part.get('image_url'), dict):
                continue
            match = _data_url_match(part)
            if match:
                yield message_index, part_index, match.group(1), match.group(2)


def _json_bytes(messages) -> int:
    """Weight of the messages on the wire, in the heavier of the two forms JSON has.

    The pinned httpx escapes every letter outside ASCII, so a Vietnamese one takes 6 bytes.
    """
    return len(json.dumps(messages, default=str))


def _room_under(cap: int) -> int:
    """How heavy the messages may be under a stated cap."""
    # Read the cap as if "MB" meant 1,000,000: some providers do, and it costs under 5% elsewhere.
    decimal_cap = cap * 1000**2 // 1024**2
    return decimal_cap - min(_UNSEEN_BODY_BYTES, int(decimal_cap * _UNSEEN_BODY_SHARE))


def _decoded_photo(data: str, image_module):
    """Upright RGB picture, at most `MAX_SIDE` long, of base64 `data`; None when unreadable."""
    try:
        picture, _ = _open_first_frame(base64.b64decode(data), image_module)
        picture = _flatten_to_rgb(picture, image_module)
        if max(picture.size) > MAX_SIDE:
            picture = _scaled(picture, MAX_SIDE, image_module)
        # Pillow would copy a comment found here into every JPEG it writes.
        picture.info = {}
        return picture
    except Exception:  # noqa: BLE001 - not a picture we can read, so it is not one we can shrink
        return None


def _jpeg_steps() -> list[tuple[int, int]]:
    """(longest side allowed, quality) from most to least readable, each lighter than the last.

    Quality drops first while letters stay clear, then the size, and quality again at the very end.
    """
    clear = range(_BEST_QUALITY, _CLEAR_QUALITY - 1, -_QUALITY_STEP)
    steps = [(MAX_SIDE, quality) for quality in clear]
    side = MAX_SIDE * _SIDE_STEP
    while side > _MIN_SIDE:
        steps.append((round(side), _CLEAR_QUALITY))
        side *= _SIDE_STEP
    blurred = range(_CLEAR_QUALITY, _LOWEST_QUALITY - 1, -_QUALITY_STEP)
    return steps + [(_MIN_SIDE, quality) for quality in blurred]


def _photos_at_step(photos: dict, originals: dict, step, image_module) -> dict:
    """Every photo as the lighter of its original and its JPEG at one (side, quality) step."""
    side, quality = step
    versions = {}
    for key, photo in photos.items():
        fitted = _scaled(photo, side, image_module) if max(photo.size) > side else photo
        encoded = _jpeg_b64(fitted, quality)
        versions[key] = min(originals[key], encoded, key=len)
    return versions


def _fitted_photos(photos: dict, originals: dict, budget: int, image_module) -> dict | None:
    """The photos in their most readable versions that fit `budget` characters together, or None.

    One step for the whole turn, so no photo is blurred to spare another. The steps are ordered, so
    halving the list finds the first one that fits in at most 6 tries of one encoding per photo.
    """
    steps = _jpeg_steps()
    best = None
    low, high = 0, len(steps)
    probe = 0  # a photo saved as a heavy PNG often fits as soon as it is a JPEG
    while low < high:
        versions = _photos_at_step(photos, originals, steps[probe], image_module)
        if sum(map(len, versions.values())) <= budget:
            best, high = versions, probe
        else:
            low = probe + 1
        probe = (low + high) // 2
    if best is None:
        return None
    # A photo that was lighter from the start than the heaviest one is now gets its original back
    # when the budget allows it: re-encoding it would cost detail and win nothing.
    heaviest = max(map(len, best.values()))
    spare = budget - sum(map(len, best.values()))
    for key in sorted(best, key=lambda key: len(originals[key])):
        extra = len(originals[key]) - len(best[key])
        if len(originals[key]) <= heaviest and extra <= spare:
            best[key] = originals[key]
            spare -= extra
    return best


def _with_urls(messages: list, urls: dict[tuple[int, int], str]) -> list:
    """A copy of `messages` with the image URLs at (message index, part index) replaced."""
    changed = list(messages)
    for (message_index, part_index), url in urls.items():
        message = changed[message_index]
        parts = list(message['content'])
        part = parts[part_index]
        parts[part_index] = dict(part, image_url=dict(part['image_url'], url=url))
        changed[message_index] = dict(message, content=parts)
    return changed


def _shrunk(messages: list, cap, image_module) -> list | None:
    """`messages` with lighter photos, or None when that would not be worth sending."""
    pictures = {(at, part): data for at, part, _, data in _image_parts(messages)}
    # Icons and pictures nobody can read travel as they are.
    decoded = {
        key: _decoded_photo(data, image_module)
        for key, data in pictures.items()
        if len(data) >= _ICON_CHARS
    }
    photos = {key: photo for key, photo in decoded.items() if photo is not None}
    if not photos:
        return None
    all_pictures = sum(map(len, pictures.values()))
    photo_weight = sum(len(pictures[key]) for key in photos)
    most_allowed = photo_weight - math.ceil(all_pictures * _LEAST_SAVING)
    total = _json_bytes(messages)
    room = _room_under(cap) if cap else None
    if room is not None and total > room:
        # A picture that becomes a JPEG may get a longer URL prefix than it had.
        everything_else = total - photo_weight + len(photos) * len(_JPEG_URL_PREFIX)
        budget = min(room - everything_else, most_allowed)
    else:
        # No cap, or one that was not passed, so the figure is about something else.
        budget = min(int(photo_weight * _BLIND_TARGET), most_allowed)
    if budget <= 0:
        return None
    fitted = _fitted_photos(photos, pictures, budget, image_module)
    if fitted is None:
        return None
    result = _with_urls(
        messages,
        {
            key: _JPEG_URL_PREFIX + data
            for key, data in fitted.items()
            if data is not pictures[key]
        },
    )
    # The promise is about the finished document, so that is what gets weighed.
    return None if room is not None and _json_bytes(result) > room else result


def shrink_images(messages, error_text: str = '') -> tuple[list, bool]:
    """(messages with lighter photos, True), or (the messages as they were, False).

    False means a resend would be refused again: no photo worth shrinking, no Pillow, or no readable
    version under the cap stated in `error_text`. The caller's list is never modified.
    """
    original = list(messages or [])
    try:
        from PIL import Image

        result = _shrunk(original, stated_request_cap(error_text), Image)
    except Exception:  # noqa: BLE001 - the customer's turn goes on with the older fallbacks
        result = None
    return (original, False) if result is None else (result, True)
