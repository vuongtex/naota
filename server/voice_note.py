"""Voice notes: Naota reads a short message aloud and attaches the recording to its reply.

The idea is taken from OpenMausBot. Some replies work better spoken than written, such as a
morning summary to hear on the road, or a reminder played for someone at home. The bundled
plugin `voice-note` provides the tool `naota_voice_note`, which turns a short text into an mp3
inside the brain's `attachments/voice/`, and the reply embeds that file. The dashboard shows an
audio player (chat-render.js) while Telegram and the other channels send the file itself. The
text stays visible as the caption, so the chat is still readable and searchable without playback.

Edge TTS does the speaking (free, and the app's default voice engine). The voice follows the
language of the text unless a voice is named. A note holds at most MAX_CHARS characters, the same
limit as OpenMausBot.

If ElevenLabs is the voice picked in Settings > Voice, it reads notes as well, so Naota sounds
alike in notes and in chat. Should ElevenLabs fail (quota used up, key revoked), Edge reads the
note rather than no note being made.
"""

import os
import re
import sys
import time
from contextlib import suppress
from pathlib import Path

MAX_CHARS = 1000
VI_VOICE = 'vi-VN-HoaiMyNeural'
DEFAULT_VOICE = 'en-US-EmmaMultilingualNeural'
DEFAULT_RATE = '+0%'
_VI_CHARS = re.compile(r'[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]', re.I)
_VOICE_NAME = re.compile(r'^[a-z]{2,3}-[A-Z]{2}-[A-Za-z]+Neural$')
_RATE_FORM = re.compile(r'^[+-]\d{1,3}%$')
# Markdown stripped before reading aloud, in this order: (pattern, replacement, flags).
_MARKUP_RULES = (
    (r'```.*?```', ' ', re.S),
    (r'!\[[^\]]*\]\([^)]*\)', ' ', 0),
    (r'\[([^\]]+)\]\([^)]*\)', r'\1', 0),
    (r'[*_`#>|]+', ' ', 0),
    (r'https?://\S+', ' ', 0),
)
_VOICE_DIR = ('attachments', 'voice')


def _is_voice_name(value: str) -> bool:
    return _VOICE_NAME.match(value) is not None


def valid_edge_voice(voice) -> bool:
    """True for an Edge voice name or for "auto" (meaning: match the text's language)."""
    candidate = str(voice or '').strip()
    return candidate == 'auto' or _is_voice_name(candidate)


def _english(text: str) -> bool:
    """A note in English stays English even when it names a Vietnamese page or person."""
    with suppress(Exception):
        from phien_am import is_english_text

        return is_english_text(text)
    return False


def _fitted_to_language(text: str, settings_voice: str) -> str:
    with suppress(Exception):
        from phien_am import speech_plan

        return speech_plan(text, settings_voice)[1]
    return settings_voice


def pick_voice(text: str, voice: str = '', chosen: str = '') -> str:
    """Which voice reads the note.

    A voice named by the tool wins. Otherwise the owner's Edge voice from Settings is adapted to
    the note's language (a Vietnamese voice for Vietnamese, an English speaker of the same gender
    for English; see phien_am.speech_plan). With nothing set, or "auto", the language default.
    """
    requested = str(voice or '').strip()
    if requested and _is_voice_name(requested):
        return requested
    settings_voice = str(chosen or '').strip()
    if settings_voice != 'auto' and _is_voice_name(settings_voice):
        return _fitted_to_language(text, settings_voice)
    looks_vietnamese = _VI_CHARS.search(text or '') is not None
    if looks_vietnamese and not _english(text):
        return VI_VOICE
    return os.getenv('TTS_VOICE', '') or DEFAULT_VOICE


def spoken(text: str) -> str:
    """The words the voice reads: markdown syntax and links gone, the wording kept."""
    plain = str(text or '')
    for pattern, replacement, flags in _MARKUP_RULES:
        plain = re.sub(pattern, replacement, plain, flags=flags)
    return ' '.join(plain.split())


def _store_audio(vault_root: str, audio: bytes) -> str:
    """Save the recording into attachments/voice/ in one atomic step; returns the file name."""
    target_dir = Path(vault_root).joinpath(*_VOICE_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('voice-%Y%m%d-%H%M%S')
    name = f'{stamp}-{os.getpid() % 1000:03d}.mp3'
    target = target_dir / name
    partial = target.with_suffix('.tmp')
    partial.write_bytes(audio)
    os.replace(partial, target)
    with suppress(OSError):
        target.chmod(0o600)
    return name


def _failure(message: str) -> dict:
    return {'ok': False, 'error': message}


def _text_problem(words: str) -> str:
    if len(words) > MAX_CHARS:
        return f'text longer than {MAX_CHARS} characters; shorten it'
    return '' if words else 'empty text'


async def make(vault_root: str, text: str, voice: str = '', synth=None) -> dict:
    """Returns {ok, rel_path, voice, chars}, or {ok: False, error}.

    Tests may pass `synth(text, voice) -> bytes`; otherwise the selected engine reads the note
    (Edge, unless ElevenLabs is picked).
    """
    if not vault_root:
        return _failure('no brain for this turn')
    script = spoken(text)
    problem = _text_problem(script)
    if problem:
        return _failure(problem)
    reader = pick_voice(script, voice, _chosen_edge_voice())
    speak = synth if synth is not None else _chosen_synth()
    try:
        audio = await speak(script, reader)
    except Exception as error:  # noqa: BLE001
        return _failure(f'{type(error).__name__}: {error}')
    if audio:
        saved_as = _store_audio(vault_root, audio)
        rel_path = '/'.join((*_VOICE_DIR, saved_as))
        return dict(ok=True, rel_path=rel_path, voice=reader, chars=len(script))
    return _failure('the voice engine returned no audio')


# ---- Telegram voice messages ----
# Telegram presents a file as a voice message (waveform, speed control, "Voice message" in the
# notification) only when it arrives through sendVoice as Ogg Opus. An mp3 through sendAudio was
# shown as a music track with a file name, so a note read aloud looked like a downloaded song
# rather than a message from Naota.

OPUS_RATE = 48000  # Ogg Opus granule positions are always in 48 kHz samples, whatever the source
OPUS_TIMEOUT_S = 60


def is_voice_note(path) -> bool:
    """True when `path` is a note from `make`, an mp3 inside a brain's attachments/voice/.

    Any other audio (a song, a podcast the owner asked for) still goes out as a music file.
    """
    note = Path(str(path or ''))
    folders = (note.parent.parent.name, note.parent.name)
    return note.suffix.lower() == '.mp3' and folders == _VOICE_DIR


def _ffmpeg_opus_args(source: str, target: str) -> list:
    options = {
        '-ac': '1',
        '-ar': str(OPUS_RATE),
        '-c:a': 'libopus',
        '-b:a': '32k',
        '-application': 'voip',
    }
    command = [
        'ffmpeg',
        '-nostdin',
        '-v',
        'error',
        '-y',
        '-i',
        source,
        '-vn',
        '-map_metadata',
        '-1',
    ]
    for flag, value in options.items():
        command += [flag, value]
    return [*command, target]


def _log(message: str) -> None:
    print(f'[voice note] {message}', file=sys.stderr)


def _run_ffmpeg(src: str, out_path: str):
    import subprocess

    import winproc

    return subprocess.run(
        _ffmpeg_opus_args(src, out_path),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=OPUS_TIMEOUT_S,
        creationflags=winproc.no_window(),
    )


def _encode_opus(src: str) -> bytes:
    """Blocking. `src` converted by ffmpeg to mono Ogg Opus, or b"" when ffmpeg is absent, lacks
    libopus, or fails.

    It never raises. The temp folder can be full, read-only or (on Windows) held by an antivirus
    during cleanup, and in each case the caller must still be able to send the mp3 rather than
    drop the note.
    """
    import shutil
    import tempfile

    if shutil.which('ffmpeg') is None:
        return b''
    try:
        with tempfile.TemporaryDirectory(
            prefix='naota-voice-', ignore_cleanup_errors=True
        ) as scratch:
            ogg_path = os.path.join(scratch, 'voice.ogg')
            result = _run_ffmpeg(src, ogg_path)
            produced = result.returncode == 0 and os.path.exists(ogg_path)
            return Path(ogg_path).read_bytes() if produced else b''
    except Exception as error:  # noqa: BLE001 - the mp3 is sent instead
        _log(f'Opus encoding failed: {type(error).__name__}: {error}')
        return b''


async def as_opus(path) -> bytes:
    """The note at `path` converted to Ogg Opus, b"" when that is impossible.

    ffmpeg runs on a worker thread so the event loop (all pages, chats and bots) never waits.
    """
    import asyncio

    return await asyncio.to_thread(_encode_opus, str(path))


def opus_seconds(data: bytes) -> int:
    """Length of an Ogg Opus stream in whole seconds, rounded up.

    That is the last page's granule position less the OpusHead pre-skip, at 48 kHz. Bytes that are
    not Ogg Opus give 0, and the caller then omits the duration.
    """
    head = data.find(b'OpusHead')
    last_page = data.rfind(b'OggS')
    if head < 0 or last_page < 0 or len(data) < max(head + 12, last_page + 14):
        return 0
    position = int.from_bytes(data[last_page + 6 : last_page + 14], 'little', signed=True)
    skipped = int.from_bytes(data[head + 10 : head + 12], 'little')
    # Ceiling division; a stream with no audible samples counts as zero seconds.
    return max(0, -((skipped - position) // OPUS_RATE))


def _voice_settings() -> dict:
    """The `voice` section of Settings; raises when Settings cannot be read."""
    import config as cfgmod

    return (cfgmod.read_settings() or {}).get('voice') or {}


_UNREADABLE = object()


def _voice_value(key: str):
    """One field of the voice settings, or _UNREADABLE when Settings cannot be read."""
    with suppress(Exception):
        return _voice_settings().get(key)
    return _UNREADABLE


def _chosen_edge_voice() -> str:
    """The Edge voice set in Settings > Voice, or "" when there is none or it is unreadable."""
    picked = _voice_value('edge_voice')
    return '' if picked is _UNREADABLE else str(picked or '')


def chosen_rate() -> str:
    """The Edge speed from settings `voice.rate` (like "+50%").

    DEFAULT_RATE when it is missing or not in Edge's "+N%" / "-N%" form, because Edge rejects a
    note with a malformed rate.
    """
    configured = _voice_value('rate')
    if configured is _UNREADABLE:
        return DEFAULT_RATE
    configured = str(configured or '').strip()
    return configured if _RATE_FORM.match(configured) else DEFAULT_RATE


def _eleven_then_edge(tts_eleven, settings):
    async def speak(text: str, voice: str) -> bytes:
        try:
            return await tts_eleven.synth(text, settings)
        except Exception as error:  # noqa: BLE001
            _log(f'ElevenLabs failed ({type(error).__name__}), using Edge')
            return await _edge(text, voice)

    return speak


def _chosen_synth():
    """ElevenLabs if it is the picked voice and has a key; Edge otherwise."""
    try:
        import config as cfgmod
        import tts_eleven

        settings = cfgmod.read_settings()
        eleven_selected = tts_eleven.chosen(settings)
    except Exception:  # noqa: BLE001
        return _edge
    return _eleven_then_edge(tts_eleven, settings) if eleven_selected else _edge


async def _edge(text: str, voice: str) -> bytes:
    import edge_tts  # imported late: an optional feature kept off startup (test_khoi_dong_nhe)

    with suppress(Exception):
        from phien_am import speech_plan

        text, voice = speech_plan(text, voice)
    stream = edge_tts.Communicate(text, voice, rate=chosen_rate()).stream()
    audio = bytearray()
    async for chunk in stream:
        if chunk.get('type') == 'audio':
            audio += chunk.get('data') or b''
    return bytes(audio)
