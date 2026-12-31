"""What reads the text when an Edge voice goes silent.

Edge serves each voice on its own. Measured on 2026-12-31: Hoài My and Nam Minh were cut off before
any sound in most requests (close code 1006), while the multilingual voices answered every time over
the same library, signature and network. No client-side change cures that, so after a few tries the
text goes to a multilingual voice of the same gender, which reads Vietnamese too. A voice that just
went silent is skipped for a minute, so one answer is not a mix of two voices and does not pay the
wait again for every sentence.
"""

import inspect
import time

SKIP_S = 60.0
_NEXT_VOICE = {
    'f': ('en-US-EmmaMultilingualNeural', 'en-US-AvaMultilingualNeural'),
    'm': ('en-US-AndrewMultilingualNeural', 'en-US-BrianMultilingualNeural'),
}
_silent_until: dict = {}  # voice -> monotonic time until which it is not asked first


def stand_in(voice: str) -> str:
    """The voice that takes over from `voice`: same gender, able to read any language."""
    from phien_am import voice_gender

    first, second = _NEXT_VOICE[voice_gender(voice)]
    return second if voice == first else first


def order(voice: str) -> tuple:
    """The voices to ask, best first."""
    other = stand_in(voice)
    silent = _silent_until.get(voice, 0.0) > time.monotonic()
    return (other, voice) if silent else (voice, other)


def mark_silent(voice: str) -> None:
    _silent_until[voice] = time.monotonic() + SKIP_S


def request(text: str, voice: str, rate: str):
    """One Edge request. edge-tts from 7.4.1 repeats by itself with long pauses; the callers have
    their own shorter plan, so that is switched off where it exists."""
    import edge_tts  # loaded on first use so the server starts light

    options = {'rate': rate}
    if 'max_retries' in inspect.signature(edge_tts.Communicate).parameters:
        options['max_retries'] = 0
    return edge_tts.Communicate(text, voice, **options)
