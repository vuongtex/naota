"""A Zalo send that stopped halfway: which part arrived, so nobody sends the arrived part again.

Zalo gets the words that go with a file (or with several pictures) as a message of their own, before
the files. When the files then fail, the words are already in the chat. naota-zalo says so in its error
("Send aborted halfway. Caption: delivered. Files: not delivered. ..."). An error without those words
(every other failure, an older naota-zalo, another channel) reads as None here and is treated as before.
"""

import re

import localefmt

YES, NO, UNKNOWN = 'delivered', 'not delivered', 'unknown'

_HALFWAY = re.compile(
    r'Send aborted halfway\.(?: Caption: (delivered|not delivered|unknown)\.)?'
    r' Files: (not delivered|unknown)\.'
)
_CAUSE = re.compile(r'Cause: (.+)', re.S)
_STATE_WORDS = {
    YES: ('đã tới', 'arrived'),
    NO: ('chưa tới', 'did not arrive'),
    UNKNOWN: ('không rõ đã tới chưa', 'may or may not have arrived'),
}


class PartSent(str):
    """The error of a send that stopped halfway, readable by a person, plus what became of each part:
    `words` ('' when there were none) and `file`, both YES, NO or UNKNOWN."""

    words: str
    file: str


def _build(message: str, words: str, file: str) -> PartSent:
    error = PartSent(message)
    error.words, error.file = words, file
    return error


def read(error) -> PartSent | None:
    """What arrived according to `error`, or None when it does not speak of a send stopped halfway."""
    if isinstance(error, PartSent):
        return error
    raw = str(error or '')
    found = _HALFWAY.search(raw)
    if not found:
        return None
    words, file = found.group(1) or '', found.group(2)
    cause = _CAUSE.search(raw)
    why = ' '.join(cause.group(1).split())[:200].rstrip('. ') if cause else ''
    if words == YES and file == NO:
        vi = 'Lời kèm theo đã tới, còn file thì chưa. Chỉ gửi lại file, đừng gửi lại lời.'
        en = (
            'The send stopped halfway: the text arrived, the file did not. '
            'Send only the file again, without the text.'
        )
    else:
        file_vi, file_en = _STATE_WORDS[file]
        words_vi, words_en = _STATE_WORDS.get(words, ('', ''))
        about_vi = f'lời kèm theo {words_vi}, ' if words else ''
        about_en = f'the text {words_en}, ' if words else ''
        vi = f'Gửi bị đứt giữa chừng: {about_vi}file {file_vi}. Hãy xem cuộc chat trước khi gửi lại.'
        en = (
            f'The send stopped halfway: {about_en}the file {file_en}. '
            'Look at the chat before sending anything again.'
        )
    if why:
        vi, en = f'{vi} Zalo báo: {why}', f'{en} Zalo said: {why}'
    return _build(localefmt.chu(vi, en), words, file)


def words_failed(error, unsure: bool) -> PartSent:
    """The picture arrived and the words sent after it did not (`unsure`: may have)."""
    words = UNKNOWN if unsure else NO
    state_vi, state_en = _STATE_WORDS[words]
    message = localefmt.chu(
        f'Ảnh đã tới, còn lời kèm theo {state_vi}. Đừng gửi lại ảnh. ({error})',
        f'The send stopped halfway: the picture arrived, the text {state_en}. '
        f'Do not send the picture again. ({error})',
    )
    return _build(message[:400], words, YES)
