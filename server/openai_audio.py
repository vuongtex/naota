"""OpenAI's speech and hearing models: which id to send while the vendor retires the old ones.

Sources, read 2026-12-31: https://developers.openai.com/api/docs/deprecations, the text-to-speech,
speech-to-text and realtime guides, and the Realtime API reference. As in openai_models, only the
request changes; the owner's saved choice is never rewritten. An account may not have the new
model yet, or may have lost the old one early, so every id comes with the one to try when OpenAI
answers "no such model" or "no access".
"""

import asyncio
import base64
import io
import json
import re
import time
import wave
from datetime import date, datetime, timezone

REALTIME = 'gpt-realtime-2.1'
REALTIME_MINI = 'gpt-realtime-2.1-mini'
TRANSCRIBE = 'gpt-transcribe'
SPEECH = 'gpt-4o-mini-tts'  # until its last day; REALTIME_MINI reads aloud after that

_SPEECH_END = date(2027, 1, 6)
_REALTIME_END = date(2027, 1, 20)
_TRANSCRIBE_END = date(2027, 2, 26)
_SPRING_END = date(2027, 6, 1)

# model id -> (first day it is gone, the replacement OpenAI names)
RETIRED = {
    **dict.fromkeys(
        (
            'tts-1',
            'tts-1-hd',
            'gpt-4o-mini-tts',
            'gpt-4o-mini-tts-2025-03-20',
            'gpt-4o-mini-tts-2025-12-15',
        ),
        (_SPEECH_END, REALTIME_MINI),
    ),
    **dict.fromkeys(
        ('gpt-realtime', 'gpt-realtime-2025-08-28', 'gpt-4o-realtime'), (_REALTIME_END, REALTIME)
    ),
    **dict.fromkeys(
        ('gpt-realtime-mini', 'gpt-realtime-mini-2025-12-15', 'gpt-4o-mini-realtime'),
        (_REALTIME_END, REALTIME_MINI),
    ),
    'gpt-4o-mini-transcribe-2025-03-20': (_REALTIME_END, TRANSCRIBE),
    **dict.fromkeys(
        (
            'whisper-1',
            'gpt-4o-transcribe',
            'gpt-4o-mini-transcribe',
            'gpt-4o-mini-transcribe-2025-12-15',
        ),
        (_TRANSCRIBE_END, TRANSCRIBE),
    ),
    'gpt-realtime-2': (_SPRING_END, REALTIME),
    'gpt-live-1': (_SPRING_END, 'gpt-live-1.1'),
}
# A new default the account cannot use yet -> the model it had before, while that one lives.
_BEFORE = {
    REALTIME: 'gpt-realtime',
    REALTIME_MINI: 'gpt-realtime-mini',
    TRANSCRIBE: 'gpt-4o-transcribe',
}

_REFUSED_FOR_S = 3600.0
_refused_until: dict = {}  # (key fingerprint, model) -> monotonic time


class ModelRefused(RuntimeError):
    """OpenAI has no such model for this account."""


def _today() -> date:
    return datetime.now(timezone.utc).date()


def candidates(key: str, model: str) -> list:
    """The ids to try for `model`, best first; one this key was refused lately goes last."""
    name = str(model or '').strip()
    gone_from, replacement = RETIRED.get(name.lower(), (None, None))
    if replacement:
        order = [replacement, name] if _today() >= gone_from else [name, replacement]
    else:
        order = [name]
        before = _BEFORE.get(name.lower())
        if before and _today() < RETIRED[before][0]:
            order.append(before)
    now = time.monotonic()
    return sorted(order, key=lambda item: _refused_until.get((hash(key), item), 0.0) > now)


def note_refused(key: str, model: str) -> None:
    _refused_until[hash(key), model] = time.monotonic() + _REFUSED_FOR_S


_REFUSED_CODES = ('model_not_found', 'model_not_available', 'model_deprecated')
_REFUSED_WORDS = re.compile(
    r'\bmodel\b.{0,120}(?:does not exist|not found|do(?:es)? not have access|no access'
    r'|deprecated|shut ?down|retired|not available)'
    r'|(?:not have access|no access).{0,60}\bmodel\b',
    re.I | re.S,
)


def is_refusal(status=None, error=None) -> bool:
    """Whether an answer means "this account cannot use this model" (HTTP status, error object)."""
    detail = error if isinstance(error, dict) else {'message': error}
    if status in (403, 404) or detail.get('code') in _REFUSED_CODES:
        return True
    return bool(_REFUSED_WORDS.search(str(detail.get('message') or '')))


def language_fields(model: str, code: str) -> dict:
    """The language hint in the shape `model` reads: the new models take a list."""
    if not code:
        return {}
    listed = str(model).startswith((TRANSCRIBE, 'gpt-live-transcribe'))
    return {'languages': [code]} if listed else {'language': code}


# ---- Reading aloud over the Realtime API, the only way once /audio/speech has no model left ----

# Realtime lacks three of the old voices; each goes to the nearest one it has.
_REALTIME_VOICE = {'fable': 'ballad', 'nova': 'coral', 'onyx': 'cedar'}
_RATE = 24000
_READ_TIMEOUT_S = 60
_READ_EXACTLY = 'Read the supplied text aloud exactly as written.'


def realtime_voice(voice: str) -> str:
    name = str(voice or '').strip().lower()
    return _REALTIME_VOICE.get(name, name) or 'alloy'


def _wav(pcm: bytes) -> bytes:
    sink = io.BytesIO()
    with wave.open(sink, 'wb') as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(_RATE)
        clip.writeframes(pcm)
    return sink.getvalue()


def _reading_frames(text: str, voice: str, speed: float) -> list:
    pace = min(1.5, max(0.25, float(speed)))
    output = {'format': {'type': 'audio/pcm', 'rate': _RATE}, 'voice': realtime_voice(voice)}
    said = {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': text}]}
    return [
        {
            'type': 'session.update',
            'session': {'type': 'realtime', 'audio': {'output': {'speed': pace}}},
        },
        {
            'type': 'response.create',
            'response': {
                'output_modalities': ['audio'],
                'audio': {'output': output},
                'instructions': _READ_EXACTLY,
                'input': [said],
            },
        },
    ]


async def open_socket(url: str, headers: list):
    """A websocket to OpenAI; ModelRefused when the handshake itself says no such model."""
    import websockets

    try:
        return await websockets.connect(url, extra_headers=headers, max_size=16 * 1024 * 1024)
    except websockets.exceptions.InvalidStatusCode as error:
        if is_refusal(error.status_code):
            raise ModelRefused(f'HTTP {error.status_code}') from error
        raise


async def _read_aloud(key, model, text, voice, speed) -> bytes:
    socket = await open_socket(
        'wss://api.openai.com/v1/realtime?model=' + model, [('Authorization', 'Bearer ' + key)]
    )
    sound = bytearray()
    try:
        for frame in _reading_frames(text, voice, speed):
            await socket.send(json.dumps(frame))
        async for raw in socket:
            event = json.loads(raw)
            kind = event.get('type')
            if kind == 'response.output_audio.delta':
                sound += base64.b64decode(event.get('delta') or '')
            elif kind == 'error':
                detail = event.get('error') or {}
                failure = ModelRefused if is_refusal(error=detail) else RuntimeError
                raise failure(str(detail.get('message') or 'Realtime error')[:200])
            elif kind == 'response.done':
                status = (event.get('response') or {}).get('status')
                if status != 'completed' or not sound or len(sound) % 2:
                    raise RuntimeError(f'Realtime reading ended as {status}')
                return _wav(bytes(sound))
    finally:
        await socket.close()
    raise RuntimeError('Realtime closed before the reading was complete')


async def read_aloud(key: str, model: str, text: str, voice: str, speed: float) -> bytes:
    """`text` spoken by a Realtime model, as a WAV file."""
    return await asyncio.wait_for(_read_aloud(key, model, text, voice, speed), _READ_TIMEOUT_S)
