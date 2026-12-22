"""Size errors, stated caps, photo shrinking and EXIF orientation of server/vision_input.py.

    python tests/run.py vision_limits        (NO network)

Pinned here:
  1. Which provider errors are cured by a lighter photo, and which are not.
  2. How amounts are read ("20,100 KB", "30.000MB") and which of several is the cap.
  3. `shrink_images`: the whole serialized request fits the cap, readable photos, input untouched.
  4. Photos taken with a turned phone come out upright, whatever state their EXIF is in.
  5. Hostile error texts take time in proportion to their length.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import base64
import copy
import io
import json
import os
import random
import struct
import sys
import tempfile
import time
import warnings
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-vision-limits-'))
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
except Exception:  # noqa: BLE001, S110
    pass

import vision_input  # noqa: E402
from vision_input import (  # noqa: E402
    _image_parts,
    is_size_error,
    stated_request_cap,
    shrink_images,
)

fails = []


def check(name, ok, detail=''):
    shown = f'  [{detail}]' if detail != '' and not ok else ''
    print(('ok   ' if ok else 'FAIL ') + name + shown)
    if not ok:
        fails.append(name)


# ============================================================
# 1. Size error or not
# ============================================================
SIZE_ERRORS = (
    '413',
    'Mistral 413',
    'Anthropic 413: request_too_large',
    'OpenRouter 413: Request Entity Too Large',
    '413 Request Entity Too Large',
    'Gemini 400: Request payload size exceeds the limit: 20971520 bytes.',
    'Anthropic 400: messages.0.content.1.image.source.base64: image exceeds 5 MB maximum: '
    '6291456 bytes > 5242880 bytes',
    'Anthropic 400: image exceeds 5 MB maximum: 6291456 bytes > 5242880 bytes',
    'OpenAI 400: image_too_large',
    'Groq 413: Request too large for model',
    'Relay 413: bodies may weigh 12 MB at most, roughly 600,000 tokens',
    'Edge 413: Request Entity Too Large (rate limit: 40 calls an hour)',
    'Gemini 400: The message size (31457280 bytes) exceeds 30.000MB limit.',
    'NIM 400: Please make sure your payload is below 26214400 bytes in size',
    'Anthropic 413: Request exceeds the maximum size',
    'The reply is too big. The body you sent is too big as well',
    'reply exceeds 40 MB while your upload is too heavy',
    'the body of a tool response is too big (18 MB)',
    'function output is too heavy',
    'limit for request or response: 15 MB exceeded',
    'NhaCungCapA 400: The picture you uploaded is too big',
    'NhaCungCapB 400: photo too large, keep it under 8 MB',
    'gateway: upload of 12.4 MB exceeds 10 MB',
    'gateway: HTTP body exceeds 6,000,000 bytes',
    'gateway: body exceeds 6.000.000 bytes',
    'Payload Too Large',
    '{"error":{"code":"payload_too_large"}}',
    'Image dimensions exceed the allowed 8000 pixels',
    'Content-Length 9437184 bytes exceeds the maximum of 4194304 bytes',
    '413 body over quota: 7 MB sent, 5 MB allowed; also 40000 tokens used',
    'API 400: the tool response payload exceeds 4 MB',
    'messages.0.content.3.image.source.base64.data: At least one of the image dimensions exceed '
    'max allowed size for many-image requests: 2000 pixels',
    'client intended to send too large body: 7340032 bytes',
    # beyond the spec's table
    'S3 400: EntityTooLarge',
    'Error code: 413 - {"error": {"type": "RequestTooLarge"}}',
    'The photo, which is 7 MB, is far too large',
    'Bad response, image too large',
    'Got response 413: payload too large',
    'API error response: request too large',
    '<html><head><title>413 Request Entity Too Large</title></head></html>',
    'Upload failed\\nPayload too large\\nLimit 4 MB',
)
OTHER_ERRORS = (
    'Groq 429: Too many requests, slow down',
    'The reply payload is too big',
    'Groq 413: Request too large, tokens per minute (TPM) allowance is 9000 and this one needs '
    '13500',
    'Groq 413: Request too large for model in organization on tokens per minute (TPM)',
    'Groq 413: Request too large for model `meta-llama/llama-4-scout-17b-16e-instruct` in '
    'organization `org_x` service tier `on_demand` on tokens per minute (TPM): Limit 30000, '
    'Requested 45120, please reduce your message size and try again.',
    'Ollama 400: the request exceeds the available context size, try increasing it',
    'Relay 413: the payload exceeds its allowance of 16384 tokens',
    'Relay 413: this request is too big, count your tokens',
    'Relay 400: your input exceeds what the context window holds',
    'Relay 413: request too heavy for your rate plan, come back in 45 s',
    'Relay 502: response too large',
    'Relay 400: reply: body weighs 61 MB, exceeds the 40 MB cap',
    'Relay 502: content-length of the upstream response exceeds 40 MB',
    'Reply   body, once unzipped, exceeds 40 MB',
    'proxy: the size of the reply exceeds 25 MB',
    'Upstream 413: reply too heavy',
    'Groq 400: image input is not supported for this model',
    'OpenAI 400: Invalid content type. image_url is only supported by certain models.',
    'Anthropic 529: Overloaded',
    "OpenAI 400: This model's maximum context length is 128000 tokens",
    'API 400: max_tokens is too large: 300000',
    'API 400: the conversation is 210000 tokens, the model takes 200000 tokens',
    'API 413: prompt is too long for the context window',
    'API 429: requests per minute (RPM) exceeded',
    'API 413: request too large for your tier, limit 9000 tokens/min',
    'API 400: payload must be valid JSON',
    'API 400: unknown field "size" in payload',
    'API 400: too many images, at most 3 per message',
    'API 400: unsupported picture format, use PNG or JPEG',
    'API 401: invalid key',
    'API 500: could not write the response',
    'edge proxy: response content length exceeds 25 MB, rate limit does not apply',
    'saved a file of 7 MB',
    '',
    None,
    # beyond the spec's table
    'API 400: Invalid request: temperature is too large',
    'API 400: the number of images exceeds the limit of 4',
    'API 400: too many images: exceeds the limit of 3 per message',
    'API 504: request deadline exceeded',
    'API 400: unsupported image format, use PNG up to 20 MB',
    'The reply is too large. Limit 10 MB.',
    'Bedrock 400: Input is too long for requested model.',
    'Request rejected: maximum of 20 images exceeded',
    'HTTP 413: Too many requests',
    'API 400: exceeded the maximum response size of 10 MB',
    12345,
    {'error': 'busy'},
)
for error in SIZE_ERRORS:
    check(f'size error: {error[:70]}', is_size_error(error) is True)
    if 'TooLarge' not in error:  # the humps are what separates those words
        check(f'size error, upper case: {error[:50]}', is_size_error(error.upper()) is True)
for error in OTHER_ERRORS:
    check(f'not a size error: {str(error)[:70]}', is_size_error(error) is False)

# ============================================================
# 2. Amounts and the cap
# ============================================================
AMOUNTS = {
    '10MB': 10485760,
    '10 MB': 10485760,
    '10 mb': 10485760,
    '20 MiB': 20971520,
    '4.5 MB': 4718592,
    '4,5 MB': 4718592,
    '0,750 MB': 786432,
    '0.750 MB': 786432,
    '20,100 KB': 20582400,
    '5,242,880 bytes': 5242880,
    '5.242.880 bytes': 5242880,
    '614.400 bytes': 614400,
    '1,234.5 KB': 1264128,
    '1.234,5 KB': 1264128,
    '30.000MB': 31457280,
    '250.500 KB': 256512,
    '20.100 KB': 20582400,
    '128 KB': 131072,
    '100 MiB': 104857600,
    '2 megabytes': 2097152,
    '1 GiB': 1024**3,
    '300 kilobytes': 307200,
    '500 kbps': None,
    '10 MB/s': None,
    '1,23,45 MB': None,
    '1.2.3 MB': None,
    '1..2 MB': None,
    '5e10 MB': None,
    '31 KB': None,
    '2 GB': None,
    '5000000': None,
    '9' * 400 + ' MB': None,
    '\u0661\u0660 MB': None,
    '\u06615 MB': None,
    '5\u00b2 MB': None,
}
for written, size in AMOUNTS.items():
    for text in (written, f'limit {written}', f'exceeds {written}.'):
        got = stated_request_cap(text)
        check(f'amount: {text[:40]!r}', got == size, got)

CAPS = {
    'sent 7.5 MB, limit 4 MB': 4194304,
    'limit 4 MB, sent 7.5 MB': 4194304,
    'sent 7.5 MB limit 4 MB': 4194304,
    '6291456 bytes > 5242880 bytes': 5242880,
    'image exceeds 5 MB maximum: 6291456 bytes > 5242880 bytes': 5242880,
    'payload of 7500000 bytes exceeds 614400 bytes': 614400,
    'Request payload size exceeds the limit: 20971520 bytes.': 20971520,
    'The message size (31457280 bytes) exceeds 30.000MB limit.': 31457280,
    'Please make sure your payload is below 26214400 bytes in size': 26214400,
    'bodies may weigh 12 MB at most, roughly 600,000 tokens': 12582912,
    'Request too large. Limit 20,100 KB': 20582400,
    'upload 24,000 KB, maximum 20,100 KB': 20582400,
    'a 3 MB photo took the request over the 20 MB limit': 20971520,
    'body is 22 MB, 2 MB over the 20 MB limit': 20971520,
    'exceeds the 20 MB limit by 2 MB': 20971520,
    'at most 4 MB per picture and 20 MB per request, got 25 MB': 4194304,
    '413 body over quota: 7 MB sent, 5 MB allowed': 5242880,
    'limit of 5 MB for uploaded images exceeded': 5242880,
    'you sent 3 MB and 4 MB photos, up to 6 MB accepted': 6291456,
    'exceeds 1 MB': 1048576,
    'limit 100 KB': 102400,
    'client intended to send too large body: 7340032 bytes': None,
    'Request Entity Too Large': None,
    'max 5 bytes': None,
    'Limit 30000, Requested 45120': None,
    'limit 8192 tokens': None,
    'roughly 750,000 tokens': None,
    '': None,
    None: None,
}
for text, size in CAPS.items():
    got = stated_request_cap(text)
    check(f'cap: {text}', got == size and type(got) is type(size), got)

# ============================================================
# 3. Hostile text: linear time, never an exception
# ============================================================
# Generous enough for a busy machine; the old search needed seconds for 8,000 characters.
SECONDS = {200_000: 1.0, 1_000_000: 5.0}
REAL = ' request entity too large, limit 10 MB'
FILLERS = (
    'exceed', 'exceeds ', 'exceeds 1', 'response ', 'response: ', 'tool response ', 'request/',
    'image ', '9', '1,', '1.', '1,000', '1.000.', '1 ', '10 M', '10 MB ', 'too ', 'too many ',
    'payload ', 'limit ', 'maximum ', ' ', '\n', '\t', '(', 'ả', '\x00', '\ud800', '\u0661',
    '\u00b2', '10 MB >', '1 MB limit ', '1.,', 'aA', '\\n',
)  # fmt: skip


def seconds_for(function, text):
    # CPU time: other programs on the machine must not turn this red.
    started = time.process_time()
    result = function(text)
    return time.process_time() - started, result


for filler in FILLERS:
    for length, allowed in SECONDS.items():
        noise = (filler * (length // len(filler) + 1))[:length]
        for text in (noise, noise + REAL):
            took, answer = seconds_for(is_size_error, text)
            took_cap, cap = seconds_for(stated_request_cap, text)
            slow = max(took, took_cap)
            check(f'{length} of {filler!r}: under {allowed} s', slow < allowed, round(slow, 2))
        # The last answers are about the text that ends in a real sentence. (A number or a unit cut
        # off by the filler may swallow the start of it, never the cap.)
        check(f'{length} of {filler!r}: the real sentence is seen', answer is True)
        check(f'{length} of {filler!r}: the cap is seen', cap in (10485760, 1048576), cap)
ODD_INPUTS = ('9' * 100_000 + ' MB', '9' * 400 + 'MB', '\x00 MB \ud800', '\u00b2\u00b2 MB')
for odd in (*ODD_INPUTS, b'\xff', object()):
    nothing_read = stated_request_cap(odd) is None and not is_size_error(odd)
    check(f'odd input: {str(odd)[:20]!r}', nothing_read)

# ============================================================
# 4. Shrinking and orientation (need Pillow)
# ============================================================
try:
    from PIL import Image, ImageDraw
except Exception:  # noqa: BLE001
    Image = None

PHOTO_DIR = Path(tempfile.mkdtemp(prefix='naota-vision-photos-'))


def image_part(data, mime='image/png', **extra):
    encoded = base64.b64encode(data).decode('ascii')
    return {'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{encoded}', **extra}}


def text_part(text):
    return {'type': 'text', 'text': text}


def user(*parts):
    return [{'role': 'user', 'content': list(parts)}]


def wire_bytes(messages):
    # The pinned httpx escapes letters outside ASCII, which is also the heavier form.
    return len(json.dumps(messages))


def base64_sizes(messages):
    return [len(found[-1]) for found in _image_parts(messages)]


def shrink_checked(name, messages, error_text, expected=None):
    """Shrink, and check every promise that holds for any input."""
    before = copy.deepcopy(messages)
    result, worth_it = shrink_images(messages, error_text)
    problems = []
    if expected is not None and worth_it is not expected:
        problems.append(f'returned {worth_it}')
    if messages != before:
        problems.append('input modified')
    if not worth_it and result != list(before or []):
        problems.append('False, but the messages changed')
    if worth_it:
        old, new = base64_sizes(before), base64_sizes(result)
        cap = stated_request_cap(error_text)
        if sum(new) > 0.9 * sum(old) or any(n > o for n, o in zip(new, old, strict=True)):
            problems.append(f'pictures {old} -> {new}')
        if cap and wire_bytes(result) >= cap * 1000**2 / 1024**2:
            problems.append(f'{wire_bytes(result)} bytes over the cap {cap}')
        for old_part, new_part in zip(_image_parts(before), _image_parts(result), strict=True):
            if old_part == new_part:
                continue
            original = Image.open(io.BytesIO(base64.b64decode(old_part[-1])))
            photo = Image.open(io.BytesIO(base64.b64decode(new_part[-1])))
            photo.load()
            if new_part[2] != 'image/jpeg' or photo.format != 'JPEG':
                problems.append('not a JPEG')
            if max(photo.size) < min(384, max(original.size)):
                problems.append(f'thumbnail {photo.size}')
            if max(photo.size) > max(original.size) or min(photo.size) > min(original.size):
                problems.append(f'grew {original.size} -> {photo.size}')
            ratio = max(photo.size) / min(photo.size) * min(original.size) / max(original.size)
            if abs(ratio - 1) > 0.02:
                problems.append(f'proportions {original.size} -> {photo.size}')
            if photo.getexif().get(0x0112, 1) != 1:
                problems.append('would be turned twice')
    check(name, not problems, '; '.join(problems))
    return result, worth_it


def corner_colours(picture):
    """Nearest pure colour in the top-left, top-right, bottom-left and bottom-right corner."""
    names = {'red': (255, 0, 0), 'green': (0, 255, 0), 'blue': (0, 0, 255), 'white': (255,) * 3}
    rgb = picture.convert('RGB')
    width, height = rgb.size
    left, top = width // 8, height // 8
    right, bottom = width - 1 - left, height - 1 - top
    spots = ((left, top), (right, top), (left, bottom), (right, bottom))
    found = []
    for spot in spots:
        pixel = rgb.getpixel(spot)
        found.append(min(names, key=lambda n: sum((a - b) ** 2 for a, b in zip(names[n], pixel))))
    return tuple(found)


def corner_picture(width, height, image_mode='RGB'):
    """Stored picture: red top-left, green top-right, blue bottom-left, white bottom-right."""
    picture = Image.new('RGB', (width, height), (255, 255, 255))
    half_w, half_h = width // 2, height // 2
    picture.paste((255, 0, 0), (0, 0, half_w, half_h))
    picture.paste((0, 255, 0), (half_w, 0, width, half_h))
    picture.paste((0, 0, 255), (0, half_h, half_w, height))
    return picture.convert(image_mode)


def exif_with(value):
    exif = Image.Exif()
    exif[0x0112] = value
    return exif.tobytes()


def raw_exif(value, kind=3, offset=8, count=1):
    """EXIF block written by hand, so that broken ones are possible too."""
    entry = struct.pack('<HHIHH', 0x0112, kind, count, value & 0xFFFF, 0)
    return b'Exif\x00\x00II*\x00' + struct.pack('<IH', offset, 1) + entry + b'\x00' * 4


def saved(picture, name, **options):
    path = PHOTO_DIR / name
    picture.save(path, **options)
    return path


def opened(loaded):
    picture = Image.open(io.BytesIO(base64.b64decode(loaded[1])))
    picture.load()
    return picture


STORED = ('red', 'green', 'blue', 'white')
# Orientation: colours seen top-left, top-right, bottom-left, bottom-right, and whether sides swap.
UPRIGHT = {
    1: (('red', 'green', 'blue', 'white'), False),
    2: (('green', 'red', 'white', 'blue'), False),
    3: (('white', 'blue', 'green', 'red'), False),
    4: (('blue', 'white', 'red', 'green'), False),
    5: (('red', 'blue', 'green', 'white'), True),
    6: (('blue', 'red', 'white', 'green'), True),
    7: (('white', 'green', 'blue', 'red'), True),
    8: (('green', 'white', 'red', 'blue'), True),
}


def noise_png(width, height, seed=7):
    pixels = random.Random(seed).randbytes(width * height * 3)
    sink = io.BytesIO()
    Image.frombytes('RGB', (width, height), pixels).save(sink, 'PNG')
    return sink.getvalue()


def receipt_jpeg(width, height):
    """A page of text lines on a soft gradient, like a photographed receipt."""
    page = Image.linear_gradient('L').resize((width, height)).convert('RGB')
    draw = ImageDraw.Draw(page)
    for y in range(20, height - 20, 24):
        draw.text((30, y), f'Mon {y}: 12 x 45.000d = 540.000d ' * 8, fill=(10, 10, 10))
    sink = io.BytesIO()
    page.save(sink, 'JPEG', quality=92)
    return sink.getvalue()


if Image is None:
    print('skip shrinking and orientation: Pillow not installed')
else:
    warnings.simplefilter('ignore')  # Pillow warns about the EXIF this test damages on purpose

    # ---- 4a. load() ----
    for orientation, (corners, swapped) in UPRIGHT.items():
        for width, height, label in ((240, 160, 'small'), (2400, 1600, 'large')):
            source = corner_picture(width, height)
            name = f'{label}{orientation}.jpg'
            path = saved(source, name, exif=exif_with(orientation), quality=92)
            mime, data = loaded = vision_input.load(path)
            upright = opened(loaded)
            size = (height, width) if swapped else (width, height)
            if label == 'large':
                size = tuple(round(side * vision_input.MAX_SIDE / 2400) for side in size)
            untouched = base64.b64decode(data) == path.read_bytes()
            check(
                f'{label} JPEG, orientation {orientation}: upright',
                corner_colours(upright) == corners
                and upright.size == size
                and mime == 'image/jpeg'
                and upright.getexif().get(0x0112, 1) == 1
                and untouched == (orientation == 1 and label == 'small'),
                (corner_colours(upright), upright.size, mime, untouched),
            )
    for name, options in (('t.png', {}), ('t.webp', {'lossless': True})):
        path = saved(corner_picture(240, 160), name, exif=exif_with(6), **options)
        upright = opened(vision_input.load(path))
        check(
            f'{name} with an orientation: upright',
            corner_colours(upright) == UPRIGHT[6][0] and upright.size == (160, 240),
        )
    phone = opened(
        vision_input.load(saved(corner_picture(4000, 3000), 'phone.jpg', exif=exif_with(6)))
    )
    check('4000x3000 phone photo, orientation 6: 1176x1568', phone.size == (1176, 1568), phone.size)
    glass = Image.new('RGBA', (100, 60), (0, 0, 0, 0))
    glass_loaded = opened(vision_input.load(saved(glass, 'glass.png', exif=exif_with(8))))
    check(
        'a transparent PNG to be turned gets white behind it',
        glass_loaded.size == (60, 100)
        and glass_loaded.convert('RGB').getpixel((5, 5)) == (255, 255, 255),
    )

    good = raw_exif(6)
    damaged = {
        'orientation 0': raw_exif(0),
        'orientation 9': raw_exif(9),
        'orientation 65535': raw_exif(65535),
        'orientation as text': raw_exif(0x3636, kind=2, count=2),
        'orientation of unknown type': raw_exif(6, kind=77),
        'directory offset outside the block': raw_exif(6, offset=50_000),
        'no byte order': b'Exif\x00\x00' + b'\xff' * 40,
        'random bytes': b'Exif\x00\x00' + random.Random(3).randbytes(300),
    }
    damaged |= {f'cut to {length} bytes': good[:length] for length in range(6, 24)}
    for label, block in damaged.items():
        for width, kind in ((240, 'small'), (2000, 'large')):
            path = saved(corner_picture(width, 160), 'damaged.jpg', exif=block)
            loaded = vision_input.load(path)
            check(
                f'{kind} photo, EXIF {label}: loads as stored',
                loaded is not None and corner_colours(opened(loaded)) == STORED,
            )
    rng = random.Random(11)
    broken = 0
    for _ in range(300):
        block = bytearray(good)
        for _ in range(rng.randint(1, 5)):
            block[rng.randrange(6, len(block))] = rng.randrange(256)
        path = saved(corner_picture(64, 40), 'random.jpg', exif=bytes(block))
        broken += vision_input.load(path) is None
    check('300 photos with randomly damaged EXIF all load', broken == 0, broken)

    turned_jpeg = (PHOTO_DIR / 'small6.jpg').read_bytes()
    hidden = sys.modules.get('PIL')
    sys.modules['PIL'] = None
    try:
        check(
            'without Pillow a turned photo goes out as it is',
            vision_input.load(PHOTO_DIR / 'small6.jpg')
            == ('image/jpeg', base64.b64encode(turned_jpeg).decode('ascii')),
        )
        heavy_turn = user(text_part('xem ảnh'), image_part(b'x' * 100_000))
        same, worth_it = shrink_images(heavy_turn, '413')
        check('without Pillow nothing is shrunk', same == heavy_turn and worth_it is False)
    finally:
        sys.modules['PIL'] = hidden

    # ---- 4b. shrink_images() ----
    noise = noise_png(1568, 1200)
    icon_sink = io.BytesIO()
    Image.new('RGB', (8, 8), (200, 10, 10)).save(icon_sink, 'PNG')
    N, ICON = image_part(noise, detail='high'), image_part(icon_sink.getvalue())
    ASK, R = text_part('xem ảnh'), image_part(receipt_jpeg(1200, 1568), 'image/jpeg')
    TOO_LARGE = 'Anthropic 413: request_too_large'
    noise_length = base64_sizes(user(N))[0]

    turn = [{'role': 'system', 'content': 'sys'}, *user(ASK, N, ICON)]
    result, _ = shrink_checked('one heavy photo, no cap', turn, TOO_LARGE, True)
    check('it comes back under half', base64_sizes(result)[0] < noise_length / 2)
    check('icon, text and order kept', result[1]['content'][::2] == [ASK, ICON])
    check('other image_url keys kept', result[1]['content'][1]['image_url'].get('detail') == 'high')
    check('same input, same result', shrink_images(turn, TOO_LARGE)[0] == result)

    result, _ = shrink_checked(
        'cap of 614400 bytes', turn, f'payload of {noise_length} bytes exceeds 614400 bytes', True
    )
    check('the whole JSON under 614400 bytes', wire_bytes(result) <= 614400)
    check('the room is used, not wasted', wire_bytes(result) > 614400 * 0.7, wire_bytes(result))

    system_2mb = [{'role': 'system', 'content': 'a' * 2_000_000}, *user(ASK, N, ICON)]
    shrink_checked('text alone over the cap', system_2mb, 'exceeds 1 MB', False)
    shrink_checked('only an icon', user(ASK, ICON), '413', False)
    shrink_checked('no picture', [{'role': 'user', 'content': 'hi'}], '413', False)

    four = user(ASK, *(image_part(noise_png(1568, 1200, seed)) for seed in range(4)))
    started = time.process_time()
    result, _ = shrink_checked('four heavy photos under 2 MB', four, 'limit 2 MB', True)
    took = time.process_time() - started
    print(f'     four heavy photos: {took:.1f} s of CPU')
    check('four photos take a few seconds', took < 20, took)
    sizes = base64_sizes(result)
    check('all four of comparable weight', max(sizes) < 1.5 * min(sizes), sizes)

    vietnamese = user(text_part('ả' * 300_000), N)  # 6 bytes a letter once escaped: 1.8 MB
    shrink_checked('Vietnamese text counted in escaped bytes', vietnamese, 'limit 2.5 MB', True)
    shrink_checked('Vietnamese text over the cap when escaped', vietnamese, 'limit 1.5 MB', False)
    shrink_checked('cap far above what was sent', user(ASK, N), 'limit 200 MB', True)
    shrink_checked('cap of 128 KB', user(ASK, N), 'limit 128 KB')
    shrink_checked('cap of 100 KB, an ordinary photo', user(ASK, R), 'limit 100 KB', True)
    wordy = user(text_part('a' * 75_000), N)
    shrink_checked('cap too small for a readable photo', wordy, 'limit 100 KB', False)
    later = [{'role': 'assistant', 'content': 'ok'}, {'role': 'user', 'content': 'hi'}]
    older = user(ASK, N) + later
    shrink_checked('photo in an older message', older, '413', True)

    shrink_checked('a receipt, no cap', user(ASK, R), '413', True)
    mild = f'limit {wire_bytes(user(ASK, N)) * 9 // 10} bytes'
    result, _ = shrink_checked('cap a little below', user(ASK, N), mild, True)
    full = opened((None, list(_image_parts(result))[0][-1]))
    check('a mild cap keeps the full pixel size', full.size == (1568, 1200), full.size)

    mixed = user(N, R, image_part(receipt_jpeg(900, 700), 'image/jpeg'))
    result, _ = shrink_checked('one heavy, two medium', mixed, 'limit 4 MB', True)
    check('the medium ones stay as they are', result[0]['content'][1:] == mixed[0]['content'][1:])

    unequal = user(N, image_part(noise_png(800, 1100)))
    result, _ = shrink_checked('two photos of different size', unequal, '413', True)
    shapes = [opened((None, found[-1])) for found in _image_parts(result)]
    tables = [photo.quantization for photo in shapes]
    check('photos of one turn share one quality', tables[0] == tables[1])

    junk = [
        {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + '!' * 30_001}},
        image_part(b'not a picture ' * 3000),
        {'type': 'image_url', 'image_url': {'url': 'https://example.com/a.png'}},
    ]
    beside_junk = user(N, *junk)
    result, _ = shrink_checked('unreadable pictures and a heavy one', beside_junk, '413', True)
    check('unreadable and web pictures left alone', result[0]['content'][1:] == junk)
    big_junk = user(image_part(b'z' * 3_000_000), R)
    shrink_checked('nothing makes up for a heavy unreadable one', big_junk, 'limit 2 MB', False)

    noisy = Image.open(io.BytesIO(noise_png(600, 400)))
    noisy.paste(corner_picture(600, 400), (0, 0), Image.new('L', (600, 400), 200))
    sideways = io.BytesIO()
    noisy.save(sideways, 'JPEG', quality=95, exif=exif_with(6), comment=b'c' * 5000)
    sideways_turn = user(image_part(sideways.getvalue(), 'image/jpeg'))
    result, _ = shrink_checked('a sideways photo in a data URL', sideways_turn, '413', True)
    shrunk_data = list(_image_parts(result))[0][-1]
    shrunk_photo = opened((None, shrunk_data))
    check(
        'it comes out upright',
        corner_colours(shrunk_photo) == UPRIGHT[6][0] and shrunk_photo.height > shrunk_photo.width,
    )
    check('its comment is not carried along', b'ccccc' not in base64.b64decode(shrunk_data))

    odd_parts = [None, 'x', {'type': 'image_url'}]
    odd_parts += [{'type': 'image_url', 'image_url': odd} for odd in (None, 'x', {}, {'url': 5})]
    odd_turn = [None, 5, {'role': 'user'}, {'content': None}, *user(*odd_parts)]
    shrink_checked('odd messages', odd_turn, None, False)
    shrink_checked('odd messages and a photo', odd_turn + user(N), None, True)
    for error_text in (object(), 17, b'413', '\ud800'):
        name = f'odd error text {type(error_text).__name__}'
        shrink_checked(name, user(ASK, R), error_text, True)

    rng = random.Random(5)
    pool = [N, ICON, R, ASK, *junk, image_part(noise_png(300, 200)), image_part(noise_png(90, 90))]
    pool += [image_part(noise_png(500, 40)), image_part(receipt_jpeg(500, 900), 'image/jpeg')]
    for round_number in range(25):
        turn = [
            {'role': 'user', 'content': rng.choices(pool, k=rng.randint(1, 5))}
            for _ in range(rng.randint(1, 2))
        ]
        limit = rng.choice(('413', f'limit {rng.randint(100, 9000)} KB'))
        result, _ = shrink_checked(f'random turn {round_number}, {limit}', turn, limit)
        shape = [[p.get('type') for p in m['content']] for m in result]
        check(
            f'random turn {round_number}: same parts',
            shape == [[p.get('type') for p in m['content']] for m in turn],
        )

for nothing in (None, []):
    check(f'no messages: {nothing}', shrink_images(nothing, '413') == ([], False))
    check(f'no picture parts: {nothing}', list(_image_parts(nothing)) == [])

if fails:
    print(f'\n{len(fails)} FAILED')
    sys.exit(1)
print('\nAll passed')
