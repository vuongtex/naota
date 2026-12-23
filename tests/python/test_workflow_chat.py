"""Run with: python test_workflow_chat.py. Test names carry the behaviour codes of mo-ta.md."""
import asyncio
import sys
import time
import unicodedata
import unittest

sys.dont_write_bytecode = True
from _paths import SERVER  # noqa: E402,F401  (puts server/ on sys.path)
import workflow_chat as wc  # noqa: E402

VI = lambda vi, en: vi  # noqa: E731
EN = lambda vi, en: en  # noqa: E731
NAME = "Viết bài Facebook"

TALK = """
gộp bước 2 với 3 đi
gộp hai bước được không
Quy trình này dài quá, có cách nào gọn hơn không
Cho trợ lý khác làm bước hai
Giải thích quy trình này cho nhân viên mới hiểu
Them mot buoc chup anh truoc khi dang
thêm bước kiểm tra chính tả vào cuối
bỏ giúp anh cái bước cuối
bo buoc 3 di
BỎ BƯỚC 3 ĐI
Bỏ bước2 nha em
xoá bước 4
xóa bước 4
sua buoc 2 cho ngan lai
Sửa quy trình cho gọn
quy trình có mấy bước?
quy trinh nay lam gi vay
Có mấy bước vậy em
kể các bước ra xem
Liệt kê các bước của quy trình này
xem lại giúp chị quy trình với
em xem lai quy trinh nay co on ko
Bước 2 ai làm?
buoc 1 de lam gi
bước 3 lâu quá
đổi trợ lý ở bước 2 thành Lan
đổi tên bước 2 thành Kiểm bài
đảo thứ tự các bước lại
đưa bước 3 lên trước bước 2
Bước 1 thì ổn, bước 2 rườm rà quá
Viết lại bước 2 cho ngắn
Tạo thêm bước dịch sang tiếng Anh
Nên có bước duyệt trước khi đăng
quy trình đang thiếu bước kiểm giá
giải thích bước chụp ảnh giúp anh
dùng quy trình này như thế nào
Chạy quy trình này mất bao lâu
Đừng chạy quy trình này vội
khoan chạy đã em
wf này tối ưu được không
chuỗi này rối quá, gom lại giúp chị
sửa quy trình viết bài Facebook cho ngắn
Tại sao quy trình lại cần duyệt hai lần
them một bước chụp ảnh trước khi đăng
Sua giúp chị quy trinh nay với
bước duyệt có cần thiết không
trợ lý Lan làm chậm quá, thay người khác
Cho bước 2 chạy trước bước 1
Để bước duyệt lên đầu
Tách bước hai thành hai bước nhỏ
Viết bài về áo mới. À mà bỏ bước 3 đi
rút gọn quy trình viết bài này
merge steps 2 and 3
Remove the last step please
Can you explain this workflow?
how many steps are there
Add a step to check spelling
This workflow is too long
What does step 2 do?
shorten the workflow
let another agent do the second step
Why is the 3rd step so slow?
Explain the steps of this workflow
quy trình chạy lâu quá
Bước 2 với bước 3 giống nhau, gộp lại
Ý nghĩa của từng bước là gì
Vì sao lần nào bước 2 cũng lỗi
chỗ duyệt bài bỏ đi được ko, qt này rườm rà
thay trợ lý viết bài bằng Mai
Sau đó giản lược lại thành 3 bước nhưng đáp ứng tiêu chí cốt lõi của 7 bước.
"""

RUN = """
Viết bài bán áo thun cho mùa hè
Soạn hướng dẫn quy trình đổi trả hàng cho nhân viên
Kể các bước gói quà Tết
ke cac buoc goi qua tet
Viết bài về sữa bột cho bé
Bán đồ bước đầu cho bé ăn dặm
Bước 1 lau mặt, bước 2 thoa kem
viet bai gioi thieu sua rua mat
Viết bài 5 bước chăm sóc da
Viết bài 5 bước chăm sóc da, thêm bước chống nắng
Viết bài dạy pha cà phê: bước 1 xay hạt, bước 2 rót nước
Bước 1 rửa mặt, bước 2 thoa kem, bước 3 chống nắng
Giải thích quy trình bảo hành cho khách
Giải thích các bước trong quy trình đổi trả hàng
giai thich quy trinh bao hanh san pham nay
Sửa quy trình đổi trả hàng cho dễ hiểu
thêm bước ký nhận vào quy trình giao hàng
Soạn quy trình trực ca tuần này
Viết quy trình tiếp khách cho shop
Lập một quy trình mới cho kho
Viết bài hướng dẫn thêm bước chống nắng khi trang điểm
Tóm tắt các bước đặt hàng trên Shopee
Muốn pha cà phê ngon cần mấy bước?
Áo thun trắng, giá 199k, giao toàn quốc
Quảng cáo chuỗi cửa hàng trà sữa
Chào khách bước sang năm mới
Viết bài về trợ lý ảo cho chủ shop
Dùng quy trình này viết bài về áo mưa
chạy quy trình này cho sản phẩm nước mắm
Theo quy trình này làm giúp chị bài về giày
Sửa bài hôm qua cho ngắn hơn
phần cuối viết ngắn lại
Đổi giọng vui hơn, thêm giá 99k
Giải thích vì sao nên uống đủ nước
Có nên mua áo lông vũ không?
xem giup em bai nay
Lên kịch bản video 3 bước gấp khăn
Kiểm tra các bước gói quà trong bài hôm qua
Write a post about our new summer shirts
Write the return process for new staff
List the steps to wrap a gift
Explain the refund process to customers
Design a workflow for returns
Create a 5 step skincare guide
Run this workflow for the new shirt
How do I choose running shoes?
Explain the steps in the refund process
Take the next step in your fitness journey
Quy trình bảo hành 12 tháng: viết cho dễ hiểu
sua chua dien thoai gia re, viet bai quang cao
Nói về quy trình lên men trà kombucha
Bước vào hè nên mặc gì cho mát
Kể chuyện bước ngoặt đời em
Bước vào hè, viết bài bán quạt
Giới thiệu quy trình làm bánh trung thu của tiệm
"""


def lines(table):
    return [line for line in table.splitlines() if line]


async def stream(events, log=None, fail=None):
    try:
        for event in events:
            yield event
        if fail:
            raise fail
    finally:
        if log is not None:
            log.append("closed")


def run(events, pick=VI, **kw):
    """Follow a fake run; return the outcome, the frames sent and the close log."""
    frames, log = [], []

    async def send(frame):
        frames.append(frame)

    out = asyncio.run(wc.follow(stream(events, log, **kw), send, pick))
    return out, frames, log


START = {"type": "start", "steps": 3, "run_id": "r7"}
LAN = {"type": "step_start", "i": 0, "agent": "Lan"}
MAI = {"type": "step_start", "i": 1, "agent": "Mai"}
DONE_1 = {"type": "step_done", "i": 0}


def final(out, pick=VI, **kw):
    return wc.final_text(out, pick, **{"run_no": 2, "seconds": 41.6, **kw})


class Deciding(unittest.TestCase):
    def check(self, table, expected, **kw):
        for text in lines(table):
            with self.subTest(text):
                got = wc.decide(text, name=NAME, **kw)
                self.assertEqual(got.run, expected, got)

    def test_H2_H3_H5_N1_talk_about_the_open_workflow(self):
        self.check(TALK, False)

    def test_H1_H3_H4_H5_briefs_run(self):
        self.check(RUN, True)

    def test_H5_case_and_unicode_form_do_not_matter(self):
        for table in (TALK, RUN):
            for text in lines(table):
                want = wc.decide(text, name=NAME).run
                for form in (text.upper(), unicodedata.normalize("NFD", text)):
                    with self.subTest(form):
                        self.assertEqual(wc.decide(form, name=NAME).run, want)

    def test_H5_same_answer_without_accents(self):
        for table, want in ((TALK, False), (RUN, True)):
            for text in lines(table):
                plain = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
                plain = "".join(c for c in plain if not unicodedata.combining(c))
                with self.subTest(plain):
                    self.assertEqual(wc.decide(plain, name=NAME).run, want)

    def test_H4_open_workflow_is_known_by_name(self):
        text = "Sửa quy trình đổi trả hàng cho ngắn"
        self.assertTrue(wc.decide(text, name=NAME).run)
        self.assertFalse(wc.decide(text, name="Quy trình đổi trả hàng").run)

    def test_H6_prefix_always_runs_the_rest(self):
        for text in ("chạy: bỏ bước 3", "CHẠY : bỏ bước 3", "chay:bỏ bước 3", "run: bỏ bước 3",
                     "  Run：  bỏ bước 3", unicodedata.normalize("NFD", "Chạy: bỏ bước 3")):
            with self.subTest(text):
                got = wc.decide(text)
                self.assertEqual((got.run, got.task, got.why), (True, "bỏ bước 3", "prefix"))
        self.assertEqual(wc.decide("chạy: dòng một\ndòng hai: ba").task, "dòng một\ndòng hai: ba")
        self.assertFalse(wc.decide("cháy: bỏ bước 3").run)

    def test_H6_run_button_always_runs(self):
        for text in ("bỏ bước 3", "chạy: bỏ bước 3"):
            got = wc.decide(text, button=True)
            self.assertEqual((got.run, got.task, got.why), (True, "bỏ bước 3", "button"))

    def test_empty_and_symbol_only_messages(self):
        for text in ("", "   ", "???", "👍", None):
            self.assertTrue(wc.decide(text).run)

    def test_long_paste_is_instant(self):
        for text in ("Áo thun trắng, các bước giặt. " * 4000, "các " * 40000 + "bước 2",
                     "bước " * 20000):
            began = time.perf_counter()
            wc.decide(text)
            self.assertLess(time.perf_counter() - began, 3)

    def test_H7_notice_says_nothing_ran_why_and_how_to_force(self):
        got = wc.decide("À em ơi bỏ Bước 3 đi")
        self.assertEqual(got.about, "Bước 3")
        vi, en = wc.talk_notice(got, VI), wc.talk_notice(got, EN)
        for part in ("Chưa chạy gì cả", "“Bước 3”", "`chạy:`", "nút Chạy"):
            self.assertIn(part, vi)
        for part in ("Nothing was run", "“Bước 3”", "`run:`", "Run button"):
            self.assertIn(part, en)

    def test_H3_reshaping_into_a_number_of_steps_is_talk(self):
        said = "Sau đó giản lược lại thành 3 bước nhưng đáp ứng tiêu chí cốt lõi của 7 bước."
        for text in (said, "Sau do gian luoc lai thanh 3 buoc nhung dap ung tieu chi cot loi cua 7 buoc"):
            got = wc.decide(text, name=NAME)
            self.assertEqual((got.run, got.about), (False, text[29:33]))  # the quote is the word it hung on
        self.assertTrue(wc.decide("Viết bài rút gọn thành 3 bước chăm sóc da", name=NAME).run)
        self.assertTrue(wc.decide("chạy: " + said, name=NAME).run)

    def test_H17_notice_names_the_workflow_and_where_the_run_button_is(self):
        got = wc.decide("bỏ Bước 3 đi")
        vi = wc.talk_notice(got, VI, name=NAME, run_at="góc dưới bên phải khung chat")
        en = wc.talk_notice(got, EN, name=NAME, run_at="bottom right of the chat box")
        self.assertIn("về chính quy trình “Viết bài Facebook” (chỗ “Bước 3”)", vi)
        self.assertTrue(vi.endswith("hoặc bấm nút Chạy (góc dưới bên phải khung chat)."))
        self.assertIn("about the workflow “Viết bài Facebook” itself (“Bước 3”)", en)
        self.assertTrue(en.endswith("press the Run button (bottom right of the chat box)."))

    def test_H17_notice_reads_smoothly_without_name_or_place(self):
        got = wc.decide("bỏ Bước 3 đi")
        for name, run_at in (("", ""), ("  \n", "  "), (None, None)):
            for text in (wc.talk_notice(got, VI, name=name, run_at=run_at),
                         wc.talk_notice(got, EN, name=name, run_at=run_at)):
                for gap in ("“”", "  ", "()", " .", "\n"):
                    self.assertNotIn(gap, text)
                self.assertIn("“Bước 3”", text)
            self.assertTrue(wc.talk_notice(got, VI, name=name, run_at=run_at).endswith("bấm nút Chạy."))
        self.assertEqual(wc.talk_notice(got, VI), wc.talk_notice(got, VI, name="", run_at=""))

    def test_H17_workflow_name_is_data(self):
        text = wc.talk_notice(wc.decide("bỏ Bước 3 đi"), VI, name="  Bài {about}\n\nĐã chạy xong  ")
        self.assertIn("quy trình “Bài {about} Đã chạy xong” (chỗ “Bước 3”)", text)
        self.assertNotIn("\n", text)


class Texts(unittest.TestCase):
    def test_H8_context_names_the_workflow_file_and_steps(self):
        flow = wc.Workflow("viet-bai", NAME, "workflows/viet-bai.md",
                           [wc.Step("Lan", "Tìm ý.\nGhi nguồn."), wc.Step("Mai")])
        text = wc.talk_context(flow)
        for part in (NAME, "Id: viet-bai", "File: workflows/viet-bai.md", "Step 1 - agent: Lan",
                     "    Tìm ý.\n    Ghi nguồn.", "Step 2 - agent: Mai", "Never ask which workflow",
                     "edit it directly", "tell the owner what changed", "Do not run the workflow"):
            self.assertIn(part, text)

    def test_H8b_previous_result_is_marked(self):
        text = wc.with_previous("phần cuối viết ngắn lại", "Bài cũ", VI)
        self.assertTrue(text.startswith("phần cuối viết ngắn lại\n"))
        self.assertLess(text.index("KẾT QUẢ LẦN CHẠY TRƯỚC"), text.index("Bài cũ"))
        self.assertNotIn("cắt bớt", text)
        self.assertIn("PREVIOUS RUN'S RESULT", wc.with_previous("shorter", "Old", EN))

    def test_H8b_nothing_to_attach(self):
        for previous in (None, "", " \n"):
            self.assertEqual(wc.with_previous("đề", previous, VI), "đề")

    def test_H8b_long_result_keeps_its_head_on_a_word(self):
        text = wc.with_previous("đề", "MỞĐẦU " + "chữ " * 5000 + "KẾT", VI)
        self.assertIn("MỞĐẦU", text)
        self.assertNotIn("KẾT\n", text)
        self.assertRegex(text, r"chữ\n\[phần sau đã được cắt bớt\]$")
        self.assertGreater(text.count("chữ "), 1500)  # a 1500-word post stays whole
        self.assertIn("a" * 10 + "\n[", wc.with_previous("đề", "a" * 30, VI, limit=10))

    def test_H16_channel(self):
        core = lambda channel: channel == "agent:core"  # noqa: E731
        cases = {"agent:lan": ("agent", "lan"), "workflow:viet-bai": ("workflow", "viet-bai"),
                 "agent:core": ("general", ""), "agent:": ("general", ""), "workflow:  ": ("general", ""),
                 "web": ("general", ""), "": ("general", ""), None: ("general", ""),
                 "team:x": ("general", ""), "agent": ("general", "")}
        for channel, want in cases.items():
            with self.subTest(channel):
                got = wc.chat_target(channel, core)
                self.assertEqual((got.kind, got.id), want)


class Following(unittest.TestCase):
    def test_H9_progress_for_each_step(self):
        _, frames, _ = run([START, LAN, DONE_1, MAI, {"type": "done", "result": "x"}])
        status = [f["content"] for f in frames if f["type"] == "status"]
        self.assertEqual(status, ["Bước 1/3: Lan đang làm...", "Bước 2/3: Mai đang làm..."])
        _, frames, _ = run([MAI, {"type": "step_start"}], EN)
        status = [f["content"] for f in frames if f["type"] == "status"]
        self.assertEqual(status, ["Step 2: Mai is working...", "working..."])

    def test_H10_forwards_all_but_step_text(self):
        events = [START, LAN, {"type": "step_text", "i": 0, "content": "a"}, {"type": "mới", "x": 1},
                  DONE_1, {"type": "done", "result": "x"}, {"type": "saved"}]
        _, frames, _ = run(events)
        sent = [f["event"] for f in frames if f["type"] == "wf_event"]
        self.assertEqual(sent, [e for e in events if e["type"] != "step_text"])

    def test_H11_done(self):
        out, _, log = run([START, LAN, DONE_1, {"type": "done", "result": "Bài xong"}])
        self.assertEqual((out.state, out.result, out.steps, out.run_id), ("done", "Bài xong", 3, "r7"))
        self.assertEqual(final(out), "Xong lần chạy thứ 2: 3 bước, 42 giây.\n\nBài xong")
        self.assertIn("Run 2 finished: 3 steps, 1 second.", final(out, EN, seconds=0.1))
        self.assertEqual(log, ["closed"])

    def test_H11_empty_result_is_said(self):
        for result in (None, "", "  "):
            out, _, _ = run([START, {"type": "done", "result": result}])
            self.assertIn("Kết quả trống", final(out))
            self.assertIn("result is empty", final(out, EN))

    def test_H12_error_names_step_agent_and_reason(self):
        fail = {"type": "error", "content": "hết lượt AI"}
        for extra in ({}, {"i": 1}, {"i": 1, "agent": "Mai"}):
            out, _, _ = run([START, LAN, DONE_1, MAI, fail | extra])
            self.assertEqual((out.state, out.step, out.agent, out.broken), ("error", 1, "Mai", False))
            self.assertEqual(final(out), "Lần chạy thứ 2 bị lỗi và dừng ở bước 2/3 (Mai)."
                                         "\n\nLý do: hết lượt AI")
        self.assertIn("stopped at step 2/3 (Mai).", final(out, EN))

    def test_H12_error_with_little_detail(self):
        out, _, _ = run([START, LAN, {"type": "step_error", "i": 0, "content": "mất mạng"},
                         {"type": "error"}])
        self.assertIn("bước 1/3 (Lan).\n\nLý do: mất mạng", final(out))
        out, _, _ = run([{"type": "error", "content": None}])
        self.assertEqual(final(out), "Lần chạy thứ 2 bị lỗi và dừng.\n\n"
                                     "Lý do: không có lý do nào được ghi lại.")

    def test_H13_waiting_for_approval(self):
        wait = {"type": "wait_user", "node": "Duyệt bài", "prompt": "Đăng nhé?", "task_id": 12, "code": "K9"}
        out, _, _ = run([START, LAN, DONE_1, MAI, wait])
        self.assertEqual((out.state, out.approval["task_id"]), ("waiting", 12))
        text = final(out, approve_at="trang Việc")
        for part in ("đang chờ duyệt ở bước 2/3 (Mai) “Duyệt bài”", "Cần duyệt: Đăng nhé?",
                     "Duyệt ở: trang Việc", "Mã việc: 12", "Mã duyệt: K9"):
            self.assertIn(part, text)
        self.assertNotIn("bạn", text.replace("Đăng nhé?", ""))  # no fixed form of address
        self.assertIn("waiting for your approval", final(out, EN))
        out, _, _ = run([START, {"type": "wait_user"}])
        self.assertIn("Duyệt ở: việc đang chờ duyệt", final(out))
        out, _, _ = run([START, {"type": "wait_user", "node": 1}])
        self.assertIn("ở bước 2/3.", final(out))

    def test_H13_approved_while_listening(self):
        out, _, _ = run([START, LAN, {"type": "wait_user", "prompt": "?"}, MAI])
        self.assertEqual((out.state, out.broken, out.step), ("error", True, 1))

    def test_H14_run_that_breaks_off(self):
        out, _, log = run([START, LAN, DONE_1, MAI])
        self.assertEqual((out.state, out.broken, out.step, out.agent), ("error", True, 1, "Mai"))
        self.assertEqual(final(out), "Lần chạy thứ 2 bị đứt giữa chừng ở bước 2/3 (Mai), nên chưa có kết quả.")
        self.assertIn("broke off at step 2/3 (Mai)", final(out, EN))
        self.assertEqual(log, ["closed"])
        out, _, _ = run([])
        self.assertIn("không có bước nào đang làm dở", final(out))

    def test_H14_stream_that_raises(self):
        with self.assertLogs("workflow_chat"):
            out, _, log = run([START, LAN], fail=RuntimeError("đầy đĩa"))
        self.assertTrue(out.broken)
        self.assertIn("ở bước 1/3 (Lan)", final(out))
        self.assertIn("đầy đĩa", final(out))
        self.assertEqual(log, ["closed"])

    def test_first_ending_wins(self):
        out, _, _ = run([START, {"type": "done", "result": "x"}, {"type": "error", "content": "muộn"}])
        self.assertEqual((out.state, out.result), ("done", "x"))

    def test_H15_answer_is_not_sent_while_following(self):
        out, frames, _ = run([START, LAN, {"type": "done", "result": "BÀI"}])
        self.assertEqual({f["type"] for f in frames}, {"status", "wf_event"})
        self.assertEqual(final(out), final(out))

    def test_stream_closed_when_browser_drops_or_cancels(self):
        async def broken_send(frame):
            raise ConnectionError("gone")

        async def dropped(log):
            with self.assertRaises(ConnectionError):
                await wc.follow(stream([START, LAN], log), broken_send, VI)

        async def cancelled(log):
            async def stuck(frame):
                await asyncio.Event().wait()
            task = asyncio.create_task(wc.follow(stream([START, LAN], log), stuck, VI))
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

        for case in (dropped, cancelled):
            log = []

            async def check():
                await case(log)
                self.assertEqual(log, ["closed"])  # before the loop's own cleanup
            asyncio.run(check())


class House(unittest.TestCase):
    def test_no_long_dashes(self):
        with open(wc.__file__, encoding="utf-8") as source:
            text = source.read()
        self.assertFalse({"\u2013", "\u2014"} & set(text))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    unittest.main()
