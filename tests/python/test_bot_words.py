"""The table of sentences. Codes: loi-noi.md N-25. Sentences may be reworded, keys and places may not."""
import re
import unittest

from _bot_room import en, told, vi
from bot_words import WORDS, say

PLACES = {
    "hello": "name", "chat_id": "chat", "bell": "bot who reason", "need_default": "latest", "stuck": "count latest", "hard_one": "asked note",
    "hard_more": "count asked note", "hard_note": "note", "broken": "bot who where error nothing fix", "broken_where": "group",
    "price_held": "amounts who", "price_who": "name", "log_left_note": "note", "log_private": "text", "log_reacted": "emoji",
    "log_skipped": "reason", "leak": "folder", "no_key": "channel", "owner_key": "channel", "no_connector": "channel",
    "start_failed": "channel", "staff_image": "app path", "staff_file": "app path"}
PLAIN = """menu_help menu_person menu_id no_name other_command person_told person_not_told person_reason group_not_enabled group_open
    group_closed no_identity privacy_on privacy_fix someone broken_nothing broken_fix_login broken_fix_quota broken_fix_model log_left log_silent log_taken log_typed_more
    log_broken log_broken_auto empty_reply already_sent no_bot not_ready key_in_use old_not_stopped staff_name""".split()


class Words(unittest.TestCase):
    def test_n25_keys_and_places(self):
        self.assertEqual(set(WORDS), set(PLACES) | set(PLAIN))
        for key, pair in WORDS.items():
            for sentence in pair:
                self.assertTrue(sentence)
                self.assertLessEqual(set(re.findall(r"{(\w+)}", sentence)), set(PLACES.get(key, "").split()), key)

    def test_n25_braces_in_a_value_are_plain_text(self):
        for value in ("{name}", "{", "}{0}", "{chat} {name!r}", "\\1"):
            self.assertIn(value, told("hello", name=value))
        self.assertIn("{reason}", told("bell", bot="{reason}", who="x", reason="y"))

    def test_n25_pick_decides_the_language(self):
        self.assertEqual((say("no_bot", vi), say("no_bot", en)), WORDS["no_bot"])

    def test_n25_file_line_contract(self):
        for key in ("staff_image", "staff_file"):
            self.assertTrue(say(key, vi, app="A", path="/x").endswith("đã tải về: /x]"))
            self.assertTrue(say(key, en, app="A", path="/x").endswith("downloaded to: /x]"))


if __name__ == "__main__":
    unittest.main()
