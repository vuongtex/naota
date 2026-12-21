"""Sentence splitting for the speaker has to work on Japanese and Chinese text too.

Run it alone with: python tests/run.py voice_cjk_split

In CJK writing a full stop (`。`, `！`, `？`) is followed directly by the next character, with
no space. A splitter that waits for punctuation plus whitespace therefore never finds a break in
a Japanese paragraph: the whole answer reaches TTS as one block and the first audio is late.
"""

from _paths import SERVER  # noqa: F401
import unittest

import voice_brain

SUNNY = '今日は晴れです。'
SALES = '売上は十二万円でした。'
TOMORROW = '明日も頑張ります！'


def split_from_start(text):
    """Return (speakable sentences, offset reached) when splitting `text` from offset 0."""
    return voice_brain.split_speakable(text, 0)


class CjkSentenceSplitTests(unittest.TestCase):
    def test_a_finished_reply_is_used_up(self):
        reply = SUNNY + SALES + TOMORROW
        sentences, reached = split_from_start(reply)
        self.assertEqual(''.join(sentences), reply)
        self.assertEqual(reached, len(reply))

    def test_a_half_sentence_waits(self):
        sentences, reached = split_from_start(SUNNY + '売上は')
        # Only the closed sentence is spoken; the open tail stays for the next chunk.
        self.assertEqual(sentences, [SUNNY])
        self.assertEqual(reached, len(SUNNY))

    def test_version_numbers_are_not_sentence_ends(self):
        sentences = split_from_start('Bản 1.2.3 đã ra')[0]
        self.assertEqual(sentences, [])


if __name__ == '__main__':
    unittest.main()
