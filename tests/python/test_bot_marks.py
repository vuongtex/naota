"""Hidden marks, stuck replies, machine notices, leaked folders. Codes: goi-nguoi-that (H), mot-luot-bot (R)."""
import unittest

import _bot_room  # noqa: F401
import bot_marks as M


class NeedHuman(unittest.TestCase):
    def check(self, raw, text, note):
        self.assertEqual(M.take_need_human(raw), (text, note), raw)

    def test_h1_h5_canonical_empty_absent(self):
        self.check("Dạ để em hỏi anh phụ trách\n<!-- NAOTA_NEED_HUMAN: Chị Hạnh hỏi trả góp 3 tháng -->",
                   "Dạ để em hỏi anh phụ trách", "Chị Hạnh hỏi trả góp 3 tháng")
        self.check("Dạ vâng <!-- NAOTA_NEED_HUMAN: -->", "Dạ vâng", "")
        same = "  Dạ  còn ạ.\n\n\n\nchị xem nhé \n"
        self.check(same, same, None)
        self.check("Anh cần human support? naota là gì", "Anh cần human support? naota là gì", None)
        self.assertEqual(M.take_need_human(M.NEED_HUMAN.format("a")), ("", "a"))

    def test_h3_badly_written_marks(self):
        for raw in ("Dạ <!-- naota need human khách đòi hoàn tiền", "Dạ <!--NAOTA-NEED-HUMAN: khách đòi hoàn tiền-->",
                    "Dạ `<!-- NAOTA_NEED_HUMAN: khách đòi hoàn tiền -->`", "Dạ\n```html\n<!-- Naota_Need_Human: khách đòi hoàn tiền -->\n```",
                    "Dạ <!- NAOTA_NEED_HUMAN: khách đòi hoàn tiền ->", "Dạ NAOTA_NEED_HUMAN: khách đòi hoàn tiền",
                    "Dạ [NAOTA_NEED_HUMAN: khách đòi hoàn tiền]", "Dạ &lt;!-- NAOTA_NEED_HUMAN: khách đòi hoàn tiền --&gt;",
                    "Dạ <!\u2014 NAOTA_NEED_HUMAN: khách đòi hoàn tiền \u2014>"):
            self.check(raw, "Dạ", "khách đòi hoàn tiền")

    def test_h3_no_spare_blank_lines(self):
        self.check("Một\n\n<!-- NAOTA_NEED_HUMAN: x -->\n\nHai", "Một\n\nHai", "x")
        self.check("Một\n<!-- NAOTA_NEED_HUMAN: x -->\nHai", "Một\nHai", "x")
        self.check("Một <!-- NAOTA_NEED_HUMAN: x --> hai.", "Một hai.", "x")

    def test_h4_arrows_first_note_and_limits(self):
        self.check("Dạ <!-- NAOTA_NEED_HUMAN: đổi hộp 6 -> hộp 12 --> ạ", "Dạ ạ", "đổi hộp 6 -> hộp 12")
        self.check("Dạ <!-- NAOTA_NEED_HUMAN: hộp 6 --> hộp 12 --> ạ", "Dạ ạ", "hộp 6 --> hộp 12")
        self.check("A <!-- NAOTA_NEED_HUMAN: --> B <!-- NAOTA_NEED_HUMAN: hai --> C <!-- NAOTA_NEED_HUMAN: ba -->", "A B C", "hai")
        self.check("A <!-- NAOTA_NEED_HUMAN: dòng\nmột", "A", "dòng một")
        self.assertEqual(len(M.take_need_human("<!-- NAOTA_NEED_HUMAN: " + "x" * 600)[1]), 500)
        text, note = M.take_need_human('Dạ <!-- NAOTA_NEED_HUMAN: gấp <!-- NAOTA_ASK: {"q":1} -->')
        self.assertEqual(note, "gấp")
        self.assertEqual(M.drop_hidden(text), "Dạ")


class Silence(unittest.TestCase):
    def test_h8_owner_mark(self):
        self.assertEqual(M.take_silence("Khách xin xem nhà chủ nhật [bao_chu]"), ("", "owner", "Khách xin xem nhà chủ nhật"))
        self.assertEqual(M.take_silence("[BAO_CHU] hỏi\ngiá riêng"), ("", "owner", "hỏi giá riêng"))
        self.assertEqual(M.take_silence("[IM_LANG]\n[BAO_CHU] x"), ("", "owner", "x"))
        self.assertEqual(len(M.take_silence("[BAO_CHU]" + "y" * 400)[2]), 300)

    def test_silent_mark_and_misspellings(self):
        for raw in ("[IM_LANG]", "[im lang]", "`[IM-LANG]`", "[IM_LANG", "IM_LANG", "[IM LẶNG]", "**[Im_Lang]**"):
            self.assertEqual(M.take_silence(raw), ("", "silent", ""), raw)
        for raw in ("[bao chu] a", "[BÁO CHỦ] a", "BAO_CHU a", "[BAO_CHU a"):
            self.assertEqual(M.take_silence(raw)[1:], ("owner", "a"), raw)
        for raw in ("Dạ còn ạ", "anh im lặng thế", "để em báo chủ shop"):
            self.assertEqual(M.take_silence(raw), (raw, "", ""))


class Stuck(unittest.TestCase):
    def test_h6_says_it_does_not_know(self):
        for text in ("Dạ em chưa có thông tin về món này ạ", "Em không rõ giá sỉ ạ", "Để em hỏi lại anh phụ trách nhé", "Dạ để em kiểm tra lại rồi báo chị",
                     "Em sẽ chuyển câu hỏi cho nhân viên ạ", "Nhân viên bên em sẽ liên hệ lại", "Bên em chưa có dữ liệu phần này", "em khong biet a",
                     "I don't know the answer", "I'm not sure about that price", "Let me check with the team", "I'll forward this to our staff", "我不知道"):
            self.assertTrue(M.sounds_stuck(text), text)

    def test_h6_ordinary_replies(self):
        for text in ("Dạ còn ạ, chị lấy size nào", "Em không rõ ý chị, chị nói lại giúp em nhé", "Anh chưa biết size thì đo eo giúp em", "Shop có ship toàn quốc",
                     "Áo này không bai màu", "Sure, we ship on Monday", "Dạ em gửi thông tin sản phẩm ạ", "Em đã kiểm tra, còn 3 cái ạ"):
            self.assertFalse(M.sounds_stuck(text), text)

    def test_h21_when_a_turn_is_stuck(self):
        self.assertTrue(M.is_stuck("Dạ còn", failed=True))
        self.assertTrue(M.is_stuck("Dạ còn", need_human=True))
        self.assertFalse(M.is_stuck("Dạ còn", found=False))
        self.assertTrue(M.is_stuck("Dạ còn", docs_only=True, found=False))
        self.assertFalse(M.is_stuck("Dạ còn", docs_only=True, reads_docs=True, found=False))


class Notices(unittest.TestCase):
    def test_r2_whole_reply_is_a_notice(self):
        for text in ("API Error: 529 Overloaded", "Invalid API key · Please run /login", "Not logged in · Please run /login", "Prompt is too long",
                     "Claude AI usage limit reached|1760000000", "You've hit your limit · resets 3am", "Rate limit exceeded", "insufficient_quota",
                     'API Error: 500 {"type":"error","error":{"type":"api_error"}}', '{"type":"error","error":{}}', "Error: 401 Unauthorized",
                     "Credit balance is too low", "**Request timed out.**", "You exceeded your current quota, please check your plan"):
            self.assertTrue(M.is_machine_notice(text), text)

    def test_r2_talking_about_it_is_a_reply(self):
        for text in ("Lỗi 'API Error: 529' nghĩa là máy chủ đang quá tải ạ", "Prompt is too long nghĩa là câu hỏi dài quá ạ", "API Error: 529 nghia la may chu ban a",
                     "Rate limit exceeded means you asked too often.", "Unauthorized resellers are not covered by our warranty", "", "Dạ còn ạ"):
            self.assertFalse(M.is_machine_notice(text), text)

    def test_r2_length_limit_and_plan_notice(self):
        base = "API Error: 500 "
        self.assertTrue(M.is_machine_notice(base + "x" * (400 - len(base))))
        self.assertFalse(M.is_machine_notice(base + "x" * (401 - len(base))))
        self.assertTrue(M.is_machine_notice("plan over " * 100, lambda text: text.startswith("plan over")))


    LIMIT = "You've hit your session limit \u00b7 resets 12pm (UTC)"

    @staticmethod
    def plan(text):
        """A caller's check that only looks at how the text begins."""
        return text.lower().startswith(("you've hit", "weekly limit", "you're out of extra usage", "claude usage"))

    def test_p1_a_notice_and_then_the_shop(self):
        for text in (self.LIMIT + "\nOrder 1042 ships tomorrow.", self.LIMIT + ". Order 1042 ships tomorrow.", self.LIMIT + " Order 1042 ships tomorrow.",
                     "Weekly limit reached: we sold all 500 units, restock resets Monday 9am.", self.LIMIT + "\nDạ còn ạ", self.LIMIT + "\nDon 1042 mai giao a",
                     self.LIMIT + "\n290k", self.LIMIT + "\n$20", self.LIMIT + "\n\u6709\u8d27", self.LIMIT + "\nhttps://shop.vn/ao", "Daily limit reached: 2 per customer",
                     "API Error: 500 internal error\nOrder 1042 ships tomorrow.", "API Error: 500 internal error. Order 1042 ships tomorrow.",
                     'API Error: 500 {"error":{"message":"x"}}\nOrder 1042 ships tomorrow.', "Not logged in \u00b7 Please run /login\nYour parcel left today.",
                     "Please sign in again to your shop account to see the parcel.", "450 please"):
            for plan in (self.plan, None):
                self.assertFalse(M.is_machine_notice(text, plan), text)

    def test_p1_a_notice_alone(self):
        for text in (self.LIMIT, "You\u2019ve hit your weekly limit \u2219 resets Mar 3, 9am (Asia/Ho_Chi_Minh)", "API key not found", "API key not found. Please pass a valid API key.",
                     "API Error: 500 internal error", "API Error: 400 messages.1.content: text blocks must be non-empty",
                     'API Error: 401 {"type":"error","error":{"type":"authentication_error","message":"Invalid bearer"},"request_id":"req_011C"} \u00b7 Please run /login',
                     "Please run /login to sign in again.", "Session expired. Please run /login to sign in again.",
                     "OAuth token has expired. Please obtain a new token or refresh your existing token.", "Login expired \u00b7 Please run /login", "You must be logged in.", "Error: 429 Too Many Requests",
                     "Rate limit reached for gpt-5.1 in organization org-abc on tokens per min (TPM): Limit 30000, Used 29000. Please try again in 2s.",
                     "Your access token could not be refreshed because your refresh token was already used. Please log out and sign in again.",
                     "Failed to authenticate. API Error: 401 Unauthorized", "Incorrect API key provided: sk-abc***xyz. You can find your API key at https://platform.openai.com/account/api-keys.",
                     "You've hit your usage limit. Upgrade to Pro (https://openai.com/chatgpt/pricing) or try again in 2h30m."):
            self.assertTrue(M.is_machine_notice(text), text)
        self.assertTrue(M.is_machine_notice("You're out of extra usage \u00b7 resets 3pm", self.plan))

    def test_p1_long_notice_of_many_lines(self):
        text = (self.LIMIT + "\n\nWhat you can do now:\n- Wait until the limit resets at 12:00pm (UTC)\n- Run /upgrade to switch to a higher plan\n"
                "- Run /extra-usage to continue with credits\n\nTo use a different account:\n1. Run /logout\n2. Run /login and sign in with your browser\n"
                "3. Paste the code in the terminal and press Enter\n\nView your usage at https://claude.ai/settings/usage\nIf the issue continues, "
                "contact your organization administrator to increase the limit for this workspace, then restart the session and try again.")
        self.assertGreater(len(text), 400)
        self.assertTrue(M.is_machine_notice(text, self.plan))
        self.assertFalse(M.is_machine_notice(text + "\nOrder 1042 ships tomorrow.", self.plan))

    def test_q1_a_shop_tells_the_customer_to_sign_in_again(self):
        for text in ("Please log out and sign in again.", "Your session may have expired, please sign in again.", "Please log in again.", "Please sign in again",
                     "Your session has expired. Please log back in.", "You are not logged in. Please log in again.", "Please login again.",
                     "Please sign in again to see your plan.", "Bạn đăng xuất rồi đăng nhập lại giúp em nhé.", "Ban dang xuat roi dang nhap lai giup em nhe."):
            for plan in (None, lambda text: True):
                self.assertFalse(M.is_machine_notice(text, plan), text)
        for text in ("Not logged in \u00b7 Please run /login", "Invalid API key \u00b7 Please run /login", "OAuth token has expired.", "API key not found",
                     "API Error: 500 internal error", "Failed to authenticate. API Error: 401 Unauthorized", "Please run claude auth login to sign in again.", "Not logged in. Run claude auth login",
                     "Please run `codex login` to sign in again.", "Please log in again to Claude.", "OAuth token has expired. Please sign in again.",
                     "API Error: 401 Please sign in again.", 'Please log in again. {"error":{"message":"x"}}', "Invalid API key. Please sign in again.",
                     "Please sign in again at https://claude.ai/login", self.LIMIT, self.LIMIT + ". Please sign in again."):
            self.assertTrue(M.is_machine_notice(text), text)

    def test_p2_broken_plan_check(self):
        def broken(text):
            raise RuntimeError
        for text in ("Not logged in \u00b7 Please run /login", "API Error: 500 internal error", self.LIMIT):
            self.assertTrue(M.is_machine_notice(text, broken), text)
        self.assertFalse(M.is_machine_notice("Dạ còn ạ", broken))


class Folders(unittest.TestCase):
    def test_r1_every_spelling(self):
        dirs = ["/srv/naota", "D:\\Naota Data", "/app"]
        for text in ("File nằm ở /srv/naota/data/gia.xlsx ạ", "ở /SRV/Naota.", "file:///srv/naota/x", "`/srv/naota`", "\\srv\\naota\\a"):
            self.assertEqual(M.leaked_folder(text, dirs), "/srv/naota", text)
        for text in ("d:/naota data/x", "D:\\\\Naota Data\\\\x", "D:/Naota%20Data/x"):
            self.assertEqual(M.leaked_folder(text, dirs), "D:\\Naota Data", text)

    def test_r1_not_ours(self):
        for text in ("/srv/naota2/x", "/srv/naota-cu", "C:\\Users\\Khach\\Desktop", "/app/gia.txt", "trang shop.vn/srv/naota", ""):
            self.assertEqual(M.leaked_folder(text, ["/srv/naota", "/app"]), "", text)
        self.assertEqual(M.leaked_folder("/data1/x", ["/data1"]), "/data1")
        self.assertEqual(M.leaked_folder("/data/x", ["/data"]), "")


if __name__ == "__main__":
    unittest.main()
