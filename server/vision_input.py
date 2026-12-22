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
import re
from bisect import bisect_right
from itertools import accumulate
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


def _open_first_frame(data: bytes, image_module):
    picture = image_module.open(io.BytesIO(data))
    picture.load()
    if getattr(picture, 'is_animated', False):
        # For a GIF the first frame is what a person would describe.
        picture.seek(0)
    return picture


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
        picture = _open_first_frame(raw, Image)
        longest = max(picture.size)
        if longest <= MAX_SIDE and size <= MAX_RAW_BYTES and ext in _PASS_THROUGH_EXTS:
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


# Retrying a photo turn the provider rejected for its weight.
# When a provider refuses a request because of its size (an HTTP 413, "image too large", a body over
# some number of MB) the model can still see pictures: the upload was simply too heavy. NAOTA once
# handled that like a model with no vision at all, so the owner's chat told the model to admit it was
# blind and a customer bot paid a second brain to describe the photo. Now the same model gets one
# lighter copy of the turn first, and only if that fails do the old fallbacks run.

# Pieces shared by the patterns below. A byte amount is a number and a unit such as "20MB", "5 kib"
# or "6291456 bytes"; `[kmg]i?b` spells kb, kib, mb, mib, gb and gib in one go.
_NUMBER = r'\d+(?:\.\d+)?'
_BYTE_UNIT = r'[kmg]i?b|bytes?'
_BYTE_AMOUNT = re.compile(rf'\b({_NUMBER})\s*({_BYTE_UNIT})\b', re.I)

# Words that suggest some size limit was hit. On its own this cannot say WHICH limit; the checks in
# `is_size_error` sort that out.
_SIZE_WORDING = re.compile(
    '|'.join(
        (
            r'\b413\b',
            r'too(?:[ _]large| big)',
            r'payload',
            rf'exceed\w*[^.\n]{{0,60}}(?:\bsize\b|{_NUMBER}\s*(?:[km]i?b|bytes?)\b)',
        )
    ),
    re.I,
)

# Phrases that put the blame squarely on the bytes of the request or of an image in it, grouped by
# where they come from. Any one of them settles the question even if tokens or rate limits are also
# mentioned nearby (a proxy may say "max body size is 20MB (about 1,000,000 tokens)").
_REQUEST_BYTES_BLAMED = re.compile(
    '|'.join(
        (
            # Machine-readable error codes.
            r'(?:request|image)_too_large',
            # The standard 413 reason phrases.
            r'request entity too large',
            r'payload too large',
            # "<thing> is too big" style sentences.
            r'(?:body size|image|media|payload size|request body|request size)(?: is)? too (?:big|large)',
            # Sentences that state a limit and say it was passed.
            r'request exceeds the maximum size',
            r'image(?: size| dimensions)? exceed',
            r'make sure your payload is below',
        )
    ),
    re.I,
)

# Limits that a lighter photo cannot fix. Groq reports a turn over its per-minute token budget as
# "413 Request too large ... tokens per minute (TPM)", and a full context window reads "exceeds the
# available context size". Shrinking the photo only spends one more call against the same wall.
_OTHER_LIMIT = re.compile(
    '|'.join(
        (
            # Token budgets, per turn or per minute.
            r'\(tpm\)',
            r'\b\d[\d,]*[km]?\s*tokens?\b',
            r'\btokens?\s*(?:limit|/min|per minute)\b',
            r'\btoo many tokens\b',
            # The context window.
            r'\bprompt is too long\b',
            r'\bcontext (?:length|size|window)\b',
            r'\bmaximum context\b',
            # Plain request throttling.
            r'rate[ _]limit',
            r'too many requests',
            r'requests per minute',
            r'\(rpm\)',
            r'try again in',
        )
    ),
    re.I,
)

# A complaint about the size of the REPLY ("response payload too large", "response body exceeds
# 50331648 bytes") comes from a gateway capping what it passes back. The request was fine, so a
# lighter photo changes nothing.
_REPLY_SIZE = re.compile(
    r'\bresponse(?::\s*|\s+)(?:decoded\s+)?(?:body|payload|size|content[ -]length)\b', re.I
)
# ...unless the word "response" belongs to the request: tool and function results travel inside the
# request, and "request/response" or "request and response" names a limit both sides share.
_REQUEST_OWNS_RESPONSE = re.compile(r'(?:(?:tool|function|request (?:and|or)) |request/)\Z', re.I)
_OWNER_LOOKBACK = 16


def _reply_complaints(message: str) -> list[tuple[int, int]]:
    """Spans of the reply-size phrases in `message`, skipping those the request owns."""
    spans = []
    for hit in _REPLY_SIZE.finditer(message):
        start = hit.start()
        if not _REQUEST_OWNS_RESPONSE.search(message[max(0, start - _OWNER_LOOKBACK) : start]):
            spans.append(hit.span())
    return spans


def _blank_out(message: str, spans) -> str:
    """`message` with each span replaced by one space."""
    kept, cursor = [], 0
    for start, end in spans:
        kept.append(message[cursor:start])
        cursor = end
    kept.append(message[cursor:])
    return ' '.join(kept)


def is_size_error(text) -> bool:
    """True when a provider error blames the byte size of the request or one of its images.

    A model that does not take images at all is a different failure, and so is a token, context or
    rate limit, which a smaller photo would not get past.
    """
    message = str(text or '')
    reply_spans = _reply_complaints(message)
    if reply_spans:
        # The error is about the reply. It still counts only if what is left also blames the
        # request body in so many words ("response payload too large; request body too large").
        return bool(_REQUEST_BYTES_BLAMED.search(_blank_out(message, reply_spans)))
    if not _SIZE_WORDING.search(message):
        return False
    blames_bytes = _BYTE_AMOUNT.search(message) or _REQUEST_BYTES_BLAMED.search(message)
    return bool(blames_bytes) or not _OTHER_LIMIT.search(message)


# Multiplier for each unit spelling: byte(s) count as 1, then k, m and g are powers of 1024 with or
# without the "i" of the binary spelling.
_UNIT_FACTOR = {'byte': 1, 'bytes': 1}
for _power, _prefix in enumerate('kmg', start=1):
    for _spelling in (_prefix + 'b', _prefix + 'ib'):
        _UNIT_FACTOR[_spelling] = 1024**_power
del _power, _prefix, _spelling
# Only amounts in this range are read as a cap: 64 KiB up to 512 MiB. Smaller or larger numbers in an
# error are almost always something else (a header size, a file total).
_CAP_FLOOR = 2**16
_CAP_CEILING = 2**29


def parse_payload_limit_bytes(text):
    """The byte cap a size error states, or None when it names none.

    An error that quotes two amounts ("sent 7 MB, limit 4 MB") gives the cap as the smaller one: the
    error only appears because what was sent went past it.
    """
    amounts = (
        int(float(number) * _UNIT_FACTOR.get(unit.lower(), 0))
        for number, unit in _BYTE_AMOUNT.findall(str(text or ''))
    )
    return min((size for size in amounts if _CAP_FLOOR <= size <= _CAP_CEILING), default=None)


# Base64 characters; any smaller and a photo stops being legible.
SHRINK_MIN_PER_IMAGE = 96 * 1024
_RETRY_SIDES = (1280, 1024, 768, 512)
_RETRY_QUALITIES = (80, 65, 50)


def _per_image_ceiling(lengths: list[int], total_budget: int):
    """One size limit for every image so their total fits `total_budget`, leaving small ones whole.

    Images under the limit keep their size and the large ones are all cut to the same limit, which is
    as high as the budget allows. None when no image would need cutting.
    """
    ranked = sorted(lengths)
    count = len(ranked)
    below = list(accumulate(ranked, initial=0))
    # demand[i]: the total if every image from position i up were cut to the size of image i. It only
    # grows with i, so the first position whose demand passes the budget is found by bisection;
    # from there on every image is cut.
    demand = [ranked[i] * (count - i) + below[i] for i in range(count)]
    first_cut = bisect_right(demand, total_budget)
    if first_cut == count:
        return None
    level = (total_budget - below[first_cut]) // (count - first_cut)
    ceiling = max(SHRINK_MIN_PER_IMAGE, level)
    return ceiling if ranked[-1] > ceiling else None


def _image_parts(messages):
    """Yield (message index, part index, mime, base64) for every inline image."""
    for message_index, message in enumerate(messages or []):
        content = message.get('content') if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for part_index, part in enumerate(content):
            if not _is_image_part(part):
                continue
            match = _data_url_match(part)
            if match:
                yield message_index, part_index, match.group(1), match.group(2)


def _serialized_len(messages) -> int:
    try:
        return len(json.dumps(messages, ensure_ascii=False))
    except (TypeError, ValueError):
        return 0


# How the retry spends a byte cap the error stated, as shares of that cap. Images get the first share;
# the rest stays free for the system prompt, the tool list and the JSON around everything. When the
# text alone already eats that first share, images get the second share of what the text leaves.
_IMAGE_SHARE_OF_CAP = 7 / 10
_IMAGE_SHARE_WHEN_TIGHT = 17 / 20
# Whatever the cap, the retry asks for a real cut: at most this share of what was sent last time.
_MOST_KEPT_OF_SENT = 13 / 20
# With no cap in the error, the images together aim at this share of their current size.
_UNSTATED_CAP_SHARE = 9 / 20


def _image_budget(cap: int, text_cost: int, sent: int, image_count: int) -> int:
    """Total base64 characters the images may take on the retry, given the stated `cap`."""
    room = int(cap * _IMAGE_SHARE_OF_CAP) - text_cost
    if room <= 0:
        room = int((cap - text_cost) * _IMAGE_SHARE_WHEN_TIGHT)
    floor = SHRINK_MIN_PER_IMAGE * image_count
    return min(max(room, floor), int(sent * _MOST_KEPT_OF_SENT))


def shrink_target(messages, error_text: str = ''):
    """Per-image base64 ceiling for the retry, or None when smaller images cannot help.

    That is the case with no images, or when the text alone already exceeds the stated cap.
    """
    sizes = [len(data) for _, _, _, data in _image_parts(messages)]
    if not sizes:
        return None
    sent = sum(sizes)
    cap = parse_payload_limit_bytes(error_text)
    if cap is None:
        return _per_image_ceiling(sizes, int(sent * _UNSTATED_CAP_SHARE))
    text_cost = max(0, _serialized_len(messages) - sent)
    if text_cost >= cap:
        return None
    return _per_image_ceiling(sizes, _image_budget(cap, text_cost, sent, len(sizes)))


def _smaller_jpeg(data: str, target: int):
    """A smaller JPEG of one base64 image: within `target` characters when possible, else the smallest
    attempt. None without Pillow, or for bytes Pillow cannot open."""
    try:
        from PIL import Image

        picture = _flatten_to_rgb(_open_first_frame(base64.b64decode(data), Image), Image)
    except Exception:  # noqa: BLE001 - no Pillow, or not an image: nothing to shrink
        return None
    smallest = None
    longest = max(picture.size)
    for side in _RETRY_SIDES:
        resized = _scaled(picture, side, Image) if side < longest else picture
        for quality in _RETRY_QUALITIES:
            attempt = _jpeg_b64(resized, quality)
            if smallest is None or len(attempt) < len(smallest):
                smallest = attempt
            if len(attempt) <= target:
                return attempt
    return smallest


def _with_image(messages: list, message_index: int, part_index: int, data: str) -> None:
    """Swap one image part for a JPEG copy, copying the message and its content list first."""
    content = list(messages[message_index]['content'])
    part = content[part_index]
    image_url = dict(part.get('image_url') or {}, url=f'data:image/jpeg;base64,{data}')
    content[part_index] = dict(part, image_url=image_url)
    messages[message_index] = dict(messages[message_index], content=content)


def shrink_images(messages, error_text: str = '') -> tuple[list, bool]:
    """(messages, whether the images became materially smaller), never changing the list passed in.

    False means a retry would just meet the same error, so the caller carries on as before (drop the
    images, or borrow another brain's eyes).
    """
    target = shrink_target(messages, error_text)
    if target is None:
        return list(messages or []), False
    updated = list(messages or [])
    size_before = 0
    size_after = 0
    for message_index, part_index, _mime, data in list(_image_parts(updated)):
        size_before += len(data)
        smaller = _smaller_jpeg(data, target) if len(data) > target else None
        if not smaller or len(smaller) >= len(data):
            size_after += len(data)
            continue
        size_after += len(smaller)
        _with_image(updated, message_index, part_index, smaller)
    # Less than 5% smaller is the same request again, and the same error.
    if not size_before or size_after > size_before * 0.95:
        return list(messages or []), False
    return updated, True
