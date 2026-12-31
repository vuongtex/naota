"""Voice notes: a short message read aloud by Naota and attached to its reply as a recording.

The `naota_voice_note` tool (plugin `voice-note`) calls `make`, which reads a short text into an mp3
under the brain's attachments/voice/ folder; the reply then embeds that file. The dashboard shows a
player and Telegram and other channels receive the file. The written part of the reply is still
sent and saved like any other message, so nothing is lost for someone who cannot listen. Good uses:
today's appointments while the owner is driving, or a thank-you a customer can hear.

Speech comes from Edge TTS, which is free and the app's default voice engine. Unless a voice is
named, the voice matches the language of the text. A note is capped at MAX_CHARS characters
(the same cap OpenMausBot uses).

When Settings > Voice has ElevenLabs picked, notes are read by ElevenLabs as well, so Naota's
voice is the same in notes and in chat. If ElevenLabs fails (quota gone, key revoked), Edge takes
over and the note is still made.
"""

import os
import re
import sys
from contextlib import suppress
from datetime import datetime
from pathlib import Path

MAX_CHARS = 1000
VI_VOICE = 'vi-VN-HoaiMyNeural'
DEFAULT_VOICE = 'en-US-EmmaMultilingualNeural'
DEFAULT_RATE = '+0%'
_VI_CHARS = re.compile(r'[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]', re.I)
_VOICE_NAME = re.compile(r'^[a-z]{2,3}-[A-Z]{2}-[A-Za-z]+Neural$')
_RATE_FORM = re.compile(r'^[+-]\d{1,3}%$')
# Markdown removed before the note is spoken, applied top to bottom.
_MARKUP_RULES = (
    (re.compile(r'```.*?```', re.S), ' '),
    (re.compile(r'!\[[^\]]*\]\([^)]*\)'), ' '),
    (re.compile(r'\[([^\]]+)\]\([^)]*\)'), r'\1'),
    (re.compile(r'[*_`#>|]+'), ' '),
    (re.compile(r'https?://\S+'), ' '),
)
_VOICE_DIR = ('attachments', 'voice')


def _clean(value) -> str:
    return str(value or '').strip()


def valid_edge_voice(voice) -> bool:
    """True for an Edge voice name or for "auto" (meaning: match the text's language)."""
    name = _clean(voice)
    return name == 'auto' or bool(_VOICE_NAME.match(name))


def _reads_as_english(text: str) -> bool:
    """A note in English stays English even when it names a Vietnamese page or person."""
    verdict = False
    with suppress(Exception):
        from phien_am import is_english_text

        verdict = is_english_text(text)
    return verdict


def pick_voice(text: str, voice: str = '', chosen: str = '') -> str:
    """Which voice reads the note.

    A voice named by the tool wins. Otherwise the owner's Edge voice from Settings is adapted to
    the note's language (a Vietnamese voice for Vietnamese, an English speaker of the same gender
    for English; see phien_am.speech_plan). With nothing set, or "auto", the language default.
    """
    named = _clean(voice)
    if _VOICE_NAME.match(named):
        return named
    from_settings = _clean(chosen)
    if from_settings != 'auto' and _VOICE_NAME.match(from_settings):
        with suppress(Exception):
            from phien_am import speech_plan

            return speech_plan(text, from_settings)[1]
        return from_settings
    vietnamese = bool(_VI_CHARS.search(text or '')) and not _reads_as_english(text)
    return VI_VOICE if vietnamese else (os.getenv('TTS_VOICE', '') or DEFAULT_VOICE)


def spoken(text: str) -> str:
    """The words the voice reads: markdown syntax and links gone, the wording kept."""
    words = str(text or '')
    for rule, substitute in _MARKUP_RULES:
        words = rule.sub(substitute, words)
    return ' '.join(words.split())


def _store_audio(vault_root: str, audio: bytes) -> str:
    """Write the recording to attachments/voice/ atomically and return its file name."""
    folder = Path(vault_root, *_VOICE_DIR)
    os.makedirs(folder, exist_ok=True)
    name = datetime.now().strftime('voice-%Y%m%d-%H%M%S') + f'-{os.getpid() % 1000:03d}.mp3'
    final = folder / name
    staging = final.with_suffix('.tmp')
    staging.write_bytes(audio)
    os.replace(staging, final)
    with suppress(OSError):
        final.chmod(0o600)
    return name


def _failure(message: str) -> dict:
    return {'ok': False, 'error': message}


def _refusal(vault_root: str, script: str) -> str:
    """Why no note can be made from `script`, or "" when it can."""
    checks = (
        (not vault_root, 'no brain for this turn'),
        (not script, 'empty text'),
        (len(script) > MAX_CHARS, f'text longer than {MAX_CHARS} characters; shorten it'),
    )
    return next((message for failed, message in checks if failed), '')


async def make(vault_root: str, text: str, voice: str = '', synth=None) -> dict:
    """Returns {ok, rel_path, voice, chars}, or {ok: False, error}.

    Tests may pass `synth(text, voice) -> bytes`; otherwise the selected engine reads the note
    (Edge, unless ElevenLabs is picked).
    """
    script = spoken(text)
    reason = _refusal(vault_root, script)
    if reason:
        return _failure(reason)
    speaker = pick_voice(script, voice, _chosen_edge_voice())
    engine = _chosen_synth() if synth is None else synth
    try:
        audio = await engine(script, speaker)
    except Exception as error:  # noqa: BLE001
        return _failure(f'{type(error).__name__}: {error}')
    if audio:
        file_name = _store_audio(vault_root, audio)
        return {
            'ok': True,
            'rel_path': '/'.join(_VOICE_DIR + (file_name,)),
            'voice': speaker,
            'chars': len(script),
        }
    return _failure('the voice engine returned no audio')


# ---- Telegram voice messages ----
# Telegram only shows a file as a voice message (waveform, speed control, "Voice message" in the
# notification) when it comes through sendVoice as Ogg Opus. Sent as an mp3 through sendAudio it
# appeared as a music track with a file name, so a note read aloud looked like a downloaded song
# instead of a message from Naota.

OPUS_RATE = 48000  # Ogg Opus granule positions always count 48 kHz samples, whatever the source
OPUS_TIMEOUT_S = 60
_OPUS_OPTIONS = (
    ('-ac', '1'),
    ('-ar', str(OPUS_RATE)),
    ('-c:a', 'libopus'),
    ('-b:a', '32k'),
    ('-application', 'voip'),
)


def is_voice_note(path) -> bool:
    """True when `path` is a note from `make`, an mp3 inside a brain's attachments/voice/.

    Any other audio (a song, a podcast the owner asked for) still goes out as a music file.
    """
    candidate = Path(str(path or ''))
    if candidate.suffix.lower() != '.mp3':
        return False
    return (candidate.parent.parent.name, candidate.parent.name) == _VOICE_DIR


def _ffmpeg_command(source: str, target: str) -> list:
    command = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', source, '-vn']
    command += ['-map_metadata', '-1']
    for pair in _OPUS_OPTIONS:
        command.extend(pair)
    command.append(target)
    return command


def _log(message: str) -> None:
    print(f'[voice note] {message}', file=sys.stderr)


def _ogg_from_ffmpeg(source: str, folder: str) -> bytes:
    import subprocess

    import winproc

    target = os.path.join(folder, 'voice.ogg')
    finished = subprocess.run(
        _ffmpeg_command(source, target),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=OPUS_TIMEOUT_S,
        creationflags=winproc.no_window(),
    )
    if finished.returncode != 0 or not os.path.exists(target):
        return b''
    return Path(target).read_bytes()


def _encode_opus(mp3_path: str) -> bytes:
    """Blocking. `mp3_path` turned by ffmpeg into mono Ogg Opus; b"" when ffmpeg is missing, has
    no libopus, or fails.

    Nothing escapes from here. The temp folder may be full, read-only or (on Windows) locked by an
    antivirus at cleanup, and in every one of those cases the caller still has to be able to send
    the mp3 instead of losing the note.
    """
    import shutil
    import tempfile

    if not shutil.which('ffmpeg'):
        return b''
    try:
        with tempfile.TemporaryDirectory(
            prefix='naota-voice-', ignore_cleanup_errors=True
        ) as folder:
            return _ogg_from_ffmpeg(mp3_path, folder)
    except Exception as error:  # noqa: BLE001 - the mp3 is sent instead
        _log(f'Opus encoding failed: {type(error).__name__}: {error}')
        return b''


async def as_opus(path) -> bytes:
    """The note at `path` as Ogg Opus, b"" when it cannot be converted.

    ffmpeg works on a worker thread, so the event loop (every page, chat and bot) is never held up.
    """
    import asyncio

    mp3_path = str(path)
    return await asyncio.to_thread(_encode_opus, mp3_path)


def opus_seconds(data: bytes) -> int:
    """Length of an Ogg Opus stream in whole seconds, rounded up.

    Computed as the granule position of the last page minus the OpusHead pre-skip, at 48 kHz.
    Bytes that are not Ogg Opus give 0, and the caller then leaves the duration out.
    """
    head, tail = data.find(b'OpusHead'), data.rfind(b'OggS')
    readable = head >= 0 and tail >= 0 and len(data) >= max(head + 12, tail + 14)
    if not readable:
        return 0
    granule = int.from_bytes(data[tail + 6 : tail + 14], 'little', signed=True)
    pre_skip = int.from_bytes(data[head + 10 : head + 12], 'little')
    samples = granule - pre_skip
    # Round up; a stream without audible samples lasts zero seconds.
    return max(0, (samples + OPUS_RATE - 1) // OPUS_RATE)


_UNREADABLE = object()


def _voice_value(key: str):
    """One field of the `voice` section of Settings, or _UNREADABLE when Settings fail to load."""
    with suppress(Exception):
        import config

        section = (config.read_settings() or {}).get('voice') or {}
        return section.get(key)
    return _UNREADABLE


def _chosen_edge_voice() -> str:
    """The Edge voice set in Settings > Voice, or "" when there is none or it is unreadable."""
    value = _voice_value('edge_voice')
    if value is _UNREADABLE:
        return ''
    return str(value or '')


def chosen_rate() -> str:
    """The Edge speed from settings `voice.rate` (like "+50%").

    DEFAULT_RATE when it is missing or not in Edge's "+N%" / "-N%" form, because Edge rejects a
    note with a malformed rate.
    """
    value = _voice_value('rate')
    rate = '' if value is _UNREADABLE else _clean(value)
    return rate if _RATE_FORM.match(rate) else DEFAULT_RATE


def _eleven_then_edge(tts_eleven, settings):
    async def speak(words: str, voice_name: str) -> bytes:
        try:
            return await tts_eleven.synth(words, settings)
        except Exception as error:  # noqa: BLE001
            _log(f'ElevenLabs failed ({type(error).__name__}), using Edge')
        return await _edge(words, voice_name)

    return speak


def _chosen_synth():
    """ElevenLabs if it is the picked voice and has a key; Edge otherwise."""
    with suppress(Exception):
        import config
        import tts_eleven

        settings = config.read_settings()
        if tts_eleven.chosen(settings):
            return _eleven_then_edge(tts_eleven, settings)
    return _edge


async def _edge(words: str, voice_name: str) -> bytes:
    import edge_speech

    plain = words
    with suppress(Exception):
        from phien_am import speech_plan

        words, voice_name = speech_plan(words, voice_name)
    first, second = edge_speech.order(voice_name)
    failure = None
    # The first voice gets a second chance; one that stays silent hands over to the next.
    for speaker in (first, first, second):
        audio = bytearray()
        try:
            request = edge_speech.request(
                words if speaker == voice_name else plain, speaker, chosen_rate()
            )
            async for chunk in request.stream():
                if chunk.get('type') == 'audio':
                    audio.extend(chunk.get('data') or b'')
        except Exception as error:  # noqa: BLE001 - raised below when no voice speaks
            failure = error
            _log(f'Edge {speaker} failed ({type(error).__name__})')
            continue
        if audio:
            if speaker == second and first == voice_name:
                edge_speech.mark_silent(voice_name)
            return bytes(audio)
    if failure:
        raise failure
    return b''
