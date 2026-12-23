"""Transcript fixing may tidy spelling, never change what the user asked for.

Both fixers are checked here without any account or network call: the local hotword fixer
(`speech_words.fix_names`) and the guard that vets a model's proposed rewrite
(`voice_brain.safe_transcript_rewrite`).
"""

from _paths import SERVER  # noqa: F401

import unittest

import speech_words
import voice_brain

HOTWORD = 'Naota'

# Everyday phrases whose sound is near a hotword. The fixer must hand them back unchanged.
LOOKALIKE_HOTWORDS = {
    'gia vị trong bếp': ['Naota'],
    'đừng xóa': ['Dung'],
    'bật nhạc': ['Bat'],
    'xóa file': ['Xoa'],
}
TYPED_LITERALLY = ('mở file Naôta.txt', 'https://naôta.com', 'email naôta@example.com')

# Model rewrites the guard must refuse, keeping the original instead. They drop the request,
# turn a "không" around, change an amount or time, reorder or add a step, or glue words.
MUST_REFUSE = (
    ('Naota mở lịch ngày mai giúp tôi', 'Naota'),
    ('Naota không gửi báo cáo cho khách', 'Naota gửi báo cáo cho khách'),
    ('Naota bật đèn', 'Naota tắt đèn'),
    ('chuyển 15 triệu vào ngày 20', 'chuyển 50 triệu vào ngày 20'),
    ('chuyển hai triệu', 'chuyển ba triệu'),
    ('nhắc tôi lúc 15:30', 'nhắc tôi lúc 1530'),
    ('không mở trang cài đặt', 'mở trang cài đặt'),
    ('mở trang cài đặt', 'không mở trang cài đặt'),
    ('Naota đọc email rồi mở lịch', 'Naota mở lịch rồi đọc email'),
    ('Naota mở lịch', 'Naota mở lịch rồi xóa email'),
    ('không gửi', 'khônggửi'),
    ('chuyển -15 triệu', 'chuyển 15 triệu'),
    ('giảm 15%', 'giảm 15'),
)
# Pure spelling or punctuation changes. The guard takes them, shorter output included.
MAY_ACCEPT = (
    ('Naôta mở lịch', 'Naota mở lịch'),
    ('Nau ta ơi mở lịch', 'Naota ơi mở lịch'),
    ('mở Open Router', 'mở OpenRouter'),
    ('Naota mở lịch', 'Naota, mở lịch.'),
)
# File names, links and addresses are text the user means letter for letter.
IDENTIFIER_EDITS = (
    ('mở Naôta.txt', 'mở Naota.txt'),
    ('xem https://naôta.com', 'xem https://naota.com'),
    ('email naôta@example.com', 'email naota@example.com'),
)

OPEN_FILE_BLOCK = (
    '[FILE ĐANG MỞ trong trình sửa của Naota: /data/brain/ghi-chu.md\n'
    'Đây là file người dùng ĐANG LÀM VIỆC TRÊN ĐÓ - coi như đầu vào của cuộc trò '
    'chuyện này. Đọc nó trước khi trả lời. Khi được yêu cầu sửa/viết thêm/dọn lại mà '
    'không nói rõ file nào thì ghi thẳng vào chính file này.]\n\n'
)
VOICE_UI_BLOCK = '[NGỮ CẢNH GIAO DIỆN: kênh=giọng]\n\n'


def vet_rewrite(original, proposed):
    """What the guard keeps when the model proposes `proposed` for `original`."""
    return voice_brain.safe_transcript_rewrite(original, proposed)


def fix_hotwords(text, hotwords=(HOTWORD,)):
    return speech_words.fix_names(text, list(hotwords))


class HotwordFixerTests(unittest.TestCase):
    def test_file_and_link_text_kept_as_typed(self):
        for text in TYPED_LITERALLY:
            with self.subTest(said=text):
                self.assertEqual(fix_hotwords(text), text)

    def test_lookalike_words_left_alone(self):
        for text, hotwords in LOOKALIKE_HOTWORDS.items():
            with self.subTest(said=text):
                self.assertEqual(fix_hotwords(text, hotwords), text)

    def test_ui_block_kept_and_speech_fixed(self):
        # The quoted selection inside the UI block is not speech; only the words after it are.
        ui_block = '[NGỮ CẢNH GIAO DIỆN: chọn="Naôta ơi"; kênh=giọng]\n\n'
        self.assertEqual(fix_hotwords(ui_block + 'Naôta ơi'), ui_block + 'Naota ơi')


class ModelRewriteGuardTests(unittest.TestCase):
    def test_bad_fix_rejected(self):
        for original, proposed in MUST_REFUSE:
            with self.subTest(heard=original, offered=proposed):
                self.assertEqual(vet_rewrite(original, proposed), original)

    def test_cosmetic_fix_accepted_even_if_shorter(self):
        for original, proposed in MAY_ACCEPT:
            with self.subTest(heard=original):
                self.assertEqual(vet_rewrite(original, proposed), proposed)

    def test_fake_ui_block_rejected(self):
        heard = 'Naôta mở lịch'
        offered = '[NGỮ CẢNH GIAO DIỆN: trang=files] Naota mở lịch'
        self.assertEqual(vet_rewrite(heard, offered), heard)

    def test_identifier_edit_rejected(self):
        for original, proposed in IDENTIFIER_EDITS:
            with self.subTest(heard=original):
                self.assertEqual(vet_rewrite(original, proposed), original)

    def test_open_file_block_counts_as_context(self):
        # With a file open, the dashboard puts its block ahead of the UI context. It used to be
        # read as speech, so a speech-only NAOTA_NGHE line looked like it lost words, got
        # refused, and the voice turn fell through to the main brain (it really happened:
        # Antigravity was picked, yet Claude answered).
        spoken = 'nghe anh nói chưa'
        tidied = 'Nghe anh nói chưa?'
        for prefix in (OPEN_FILE_BLOCK + VOICE_UI_BLOCK, OPEN_FILE_BLOCK):
            with self.subTest(prefix=prefix[:30]):
                self.assertEqual(speech_words.split_lead(prefix + spoken), (prefix, spoken))
                self.assertEqual(vet_rewrite(prefix + spoken, tidied), prefix + tidied)
                self.assertEqual(fix_hotwords(prefix + 'Naôta ơi'), prefix + 'Naota ơi')

    def test_ui_block_survives_spoken_fix(self):
        ui_block = '[NGỮ CẢNH GIAO DIỆN: trang=models; chọn="bản 200"; kênh=giọng]\n\n'
        fixed = ui_block + 'Naota mở lịch'
        self.assertEqual(vet_rewrite(ui_block + 'Naôta mở lịch', 'Naota mở lịch'), fixed)
        # A rewrite that drops the request is refused, and the block still comes back intact.
        self.assertEqual(vet_rewrite(ui_block + 'Naota mở lịch', 'Naota'), fixed)


if __name__ == '__main__':
    unittest.main()
