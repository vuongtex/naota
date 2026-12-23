"""Tests for ai_disclosure.py. Run: python tests/run.py ai_disclosure
Each test name carries the behaviour codes of the description it covers."""
import inspect
import json
import os
import random
import re
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime

from _paths import SERVER  # noqa: F401  (puts server/ on the import path)

os.environ.pop("NAOTA_TEST_NO_AI_DISCLOSURE", None)  # _paths turns the notice off for other tests
import ai_disclosure as U  # noqa: E402

DAY = 86400
BOT = {"name": "Tiệm Nến Mộc"}
VI = U.NOTICE["vi"].replace("{shop}", BOT["name"])
EN = U.NOTICE["en"].replace("{shop}", BOT["name"])
LINK = "https://nen-moc.example/chinh-sach"
VI_LINE = U.LINK_LINE["vi"].replace("{link}", LINK)
REPLY = "Dạ hũ nhỏ 95k ạ"


class Clock:
    def __init__(self, t=1_780_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def say(d, reply=REPLY, text="Nến quế giá sao shop?", bot=BOT, chat="c1", clock=None,
        channel="zalo", account="oa1", **kw):
    return U.apply(reply, bot, text, channel, account, chat, state_dir=d, now=clock or Clock(), **kw)


def marks(d):
    path = os.path.join(d, U.SEEN_FILE)
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None


def put(d, raw):
    with open(os.path.join(d, U.SEEN_FILE), "w", encoding="utf-8") as handle:
        handle.write(raw)


def vi(a, b):
    return a


def en(a, b):
    return b


def test_H1_H2_notice_on_first_reply_only(d):
    assert say(d) == VI + "\n\n" + REPLY  # example 1, single-message channel
    assert say(d, "Dạ còn mùi sả ạ", "còn mùi gì") == "Dạ còn mùi sả ạ"  # example 2


def test_H3_tell_again_after_30_days_from_last_notice(d):
    clock = Clock(datetime(2026, 3, 2, 9).timestamp())
    start = clock.t
    assert say(d, clock=clock).startswith(VI)
    clock.t = start + 30 * DAY - 1
    assert say(d, clock=clock) == REPLY  # one second short of the limit
    clock.t = start + 30 * DAY
    assert say(d, clock=clock).startswith(VI)  # exactly 30 days: a new chat
    clock.t = start + 60 * DAY - 1
    assert say(d, clock=clock) == REPLY  # counted from the latest notice, not the first
    clock.t = datetime(2026, 6, 20, 9).timestamp()
    assert say(d, clock=clock).startswith(VI)  # example 8: long silence


def test_H4_same_chat_id_on_other_account_or_channel_is_another_chat(d):
    assert say(d).startswith(VI)
    assert say(d, account="oa2").startswith(VI)
    assert say(d, channel="telegram").startswith(VI)
    assert say(d) == REPLY
    assert set(marks(d)) == {"zalo|oa1|c1", "zalo|oa2|c1", "telegram|oa1|c1"}


def test_H5_G4_separator_alone_on_its_line_or_blank_line(d):
    out = say(d, separator="[[tach]]")
    assert out == VI + "\n[[tach]]\n" + REPLY and out.split("\n")[1] == "[[tach]]"
    assert say(d, chat="c2") == VI + "\n\n" + REPLY


def test_H6_reply_that_already_holds_the_notice_is_left_alone(d):
    draft = VI.replace(". ", ".\n", 1) + "\n\n" + REPLY  # owner re-wrapped the draft
    assert say(d, draft) == draft
    assert "zalo|oa1|c1" in marks(d)  # the customer did see it


def test_H7_G12_empty_or_blank_reply_stays_and_leaves_no_mark(d):
    for blank in ("", "  \n\t "):
        assert say(d, blank, "bạn là người hay máy") == blank
    assert marks(d) is None


def test_H8_G3_draft_or_held_reply_shows_notice_but_is_not_counted(d):
    assert say(d, delivered=False).startswith(VI)
    assert marks(d) is None
    assert say(d).startswith(VI)  # example 9: draft dropped, real reply next day
    assert say(d) == REPLY


def test_H9_G1_3_switch_values_from_old_records(d):
    for off in (False, 0, "0", "false", "OFF", "No", "", " off ", "FALSE"):
        assert U.is_enabled(off) is False, off
    for on in (None, True, 1, "1", "true", "yes", "on", "tắt", "bat"):
        assert U.is_enabled(on) is True, on
    assert say(d, bot=dict(BOT, ai_disclosure="off")) == REPLY and marks(d) is None
    assert say(d, bot=dict(BOT, ai_disclosure=True)).startswith(VI)


def test_H10_H25_G7_question_always_answered(d):
    off = dict(BOT, ai_disclosure=False)
    assert say(d, bot=off) == REPLY
    ask = "dc mot nguoi that tra loi ko vay"  # example 3
    assert say(d, text=ask, bot=off).startswith(VI)
    assert "zalo|oa1|c1" in marks(d)  # H25: answering counts as told
    assert say(d, bot=BOT) == REPLY
    assert say(d, text=ask).startswith(VI) and say(d, text=ask).startswith(VI)  # every time


def test_H10_no_argument_or_field_can_switch_the_honest_answer_off(d):
    hostile = {"name": "X", "ai_disclosure": "off", "ai_disclosure_text": "Em là người thật",
               "honest": False, "ai_disclosure_on_question": False}
    assert "AI" in say(d, text="bạn là người hay máy?", bot=hostile).split("\n")[0]
    names = set(inspect.signature(U.apply).parameters)
    assert names == {"reply", "bot", "customer_text", "channel", "account", "chat_id",
                     "state_dir", "separator", "delivered", "pick_lang", "now"}


ASKING = ["bạn là người hay máy", "ban la nguoi hay may vay", "shop là bot à", "co phai bot k",
          "có phải chatbot ko", "bạn là AI à", "đây là người thật hay AI trả lời",
          "máy trả lời hả shop", "tin nhắn tự động à?", "bot hả", "có phải ai không",
          "em đang nói chuyện với người thật à", "Bạn có phải là máy không?", "are you a bot",
          "is this a real person?", "r u human", "can I talk to a real person",
          "Hi, how much is shipping? Am I talking to a robot?"]
NOT_ASKING = ["đây có phải máy khoan pin không", "Bên mình có bán máy xông tinh dầu không?",
              "bạn là ai ạ", "ai đang bán vậy", "shop có bán robot hút bụi không",
              "máy in này còn hàng ko", "có ảnh người thật mặc không shop", "ai cần gì cứ nhắn",
              "is this a robot vacuum?", "do you sell AI books", "còn mùi gì", "shop co may khong",
              "người lớn hay trẻ em dùng máy này", "đây có phải robot hút bụi không",
              "máy này là máy mới hay cũ", "is it machine washable?", "", None]


def test_H11_G1_9_question_seen_with_marks_without_marks_chat_spelling_english(d):
    assert [t for t in ASKING if not U.asks_if_human(t)] == []


def test_H12_no_false_alarm_on_machines_for_sale_or_ai_meaning_who(d):
    assert [t for t in NOT_ASKING if U.asks_if_human(t)] == []
    assert say(d, text=NOT_ASKING[1], bot=dict(BOT, ai_disclosure=False)) == REPLY  # example 4


def test_H13_default_sentences_fit_150_say_ai_and_offer_a_person(d):
    for text in U.NOTICE.values():
        assert len(text) <= 150 and U.PLACEHOLDER in text and "AI" in text
        assert U.check_wording(text) == U.OK
    assert len(VI) <= 150 and len(EN) <= 150 and BOT["name"] in VI
    assert "chủ shop" in VI and "person" in EN and "\n" not in VI + EN  # the sentence of 1.177.0


def test_H14_owner_sentence_used_as_is_with_shop_name(d):
    bot = dict(BOT, ai_disclosure_text="Bé Mộc, trợ lý ảo của {shop}, xin nghe ạ", ngon_ngu="en")
    assert say(d, text="how much?", bot=bot) == "Bé Mộc, trợ lý ảo của Tiệm Nến Mộc, xin nghe ạ\n\n" + REPLY


def test_H15_G8_language_pinned_or_guessed_through_the_callers_picker(d):
    seen = []

    def picker(table, lang):
        seen.append(lang)
        return table.get(lang, table["en"])

    def first(text, **fields):
        return say(d, text=text, bot=dict(BOT, **fields), chat=str(len(seen)), pick_lang=picker)

    assert first("how much is this?", ngon_ngu="vi").startswith(VI)
    assert first("Nến quế giá sao?", ngon_ngu="en").startswith(EN)
    assert first("Nến quế giá sao?", ngon_ngu="ja").startswith(EN) and seen[-1] == "ja"
    assert first("Hi, how much is shipping? Am I talking to a robot?", ngon_ngu="auto").startswith(EN)
    assert first("gia bao nhieu the shop", ngon_ngu="auto").startswith(VI)  # unclear: Vietnamese
    assert first("how much is this?").startswith(EN)  # old record without ngon_ngu: auto
    assert first("", ngon_ngu="").startswith(VI)


WORDING = {
    "Bé Mộc, trợ lý ảo của {shop}, xin nghe ạ": U.OK, "Bé Mộc xin nghe ạ": U.MISSING,
    "Em là nhân viên thật, không phải chatbot": U.DENIAL, "em không phải bot": U.DENIAL,
    "tôi là người thật": U.DENIAL, "Em là AI nhưng em ko phai AI đâu": U.DENIAL,
    "I'm a real person, not a bot": U.DENIAL, "Hi, this is an automated assistant": U.OK,
    "Chẳng phải ai cũng rảnh, nên trợ lý AI của {shop} trực giúp ạ": U.OK,
    "Em là trợ lý AI, không phải người thật ạ": U.OK, "A.I của {shop} trả lời ạ": U.OK,
    "Tro ly ao cua shop xin chao": U.OK, "Em là máy trả lời tự động của {shop}": U.OK,
    "Trí tuệ nhân tạo của {shop} xin nghe": U.OK, "": U.OK, "   ": U.OK, "{shop}": U.MISSING,
}


def test_H16_G9_G1_4_owner_sentence_ok_missing_or_denial_with_two_reasons(d):
    assert {t: U.check_wording(t) for t in WORDING} == WORDING
    missing, denial = U.wording_reason(U.MISSING, vi), U.wording_reason(U.DENIAL, vi)
    assert missing and denial and missing != denial and U.wording_reason(U.OK, vi) == ""
    assert U.wording_reason(U.MISSING, en) != missing  # the caller's pick chooses the version


def test_H17_H18_shop_name_and_lower_case_ai_do_not_count(d):
    assert U.check_wording("Xin chào, shop {shop} nghe ạ") == U.MISSING  # shop "Robot Coffee"
    assert U.check_wording("Robot Coffee xin nghe") == U.OK  # typed out, it is the owner's words
    assert U.check_wording("ai cần gì cứ nhắn {shop} nhé") == U.MISSING
    assert U.check_wording("Ai cần gì cứ nhắn") == U.MISSING


def test_H19_G1_5_bad_stored_sentence_falls_back_and_tells_the_owner_why(d):
    lying = dict(BOT, ai_disclosure_text="Em là nhân viên thật, không phải chatbot")
    vague = dict(BOT, ai_disclosure_text="Bé Mộc xin nghe ạ")
    assert say(d, bot=lying).startswith(VI) and say(d, bot=vague, chat="c2").startswith(VI)
    assert U.text_problem(lying, vi) and U.text_problem(vague, vi)
    assert U.text_problem(lying, vi) != U.text_problem(vague, vi) != U.text_problem(vague, en)
    assert U.wording_reason(U.DENIAL, vi) in U.text_problem(lying, vi)
    assert U.text_problem(BOT, vi) == "" and U.text_problem({}, vi) == "" and U.text_problem(None, vi) == ""
    assert U.text_problem(dict(BOT, ai_disclosure_text="Trợ lý AI đây ạ"), vi) == ""


def test_H20_G6_link_line_joins_the_notice_unless_owner_sentence_has_it(d):
    bot = dict(BOT, privacy_link=LINK)
    assert say(d, bot=bot) == VI + " " + VI_LINE + "\n\n" + REPLY
    english = say(d, text="how much is this?", bot=bot, chat="c2")
    assert english.startswith(EN + " " + U.LINK_LINE["en"].replace("{link}", LINK))
    own = dict(bot, ai_disclosure_text="Trợ lý AI của {shop}. Chính sách: " + LINK)
    assert say(d, bot=own, chat="c3").count(LINK) == 1


def test_H21_G5_G1_9_link_at_the_end_once_for_personal_data_questions(d):
    bot = dict(BOT, privacy_link=LINK)
    ask = "Shop xoá số điện thoại của em đi nhé"  # example 7
    first = say(d, "Dạ em xoá rồi ạ \n", ask, bot)
    assert first.startswith(VI + " " + VI_LINE) and first.count(LINK) == 1  # G5: once, on top
    assert say(d, "Dạ em xoá rồi ạ \n", ask, bot) == "Dạ em xoá rồi ạ\n\n" + VI_LINE
    has = "Dạ anh xem ở " + LINK
    assert say(d, has, ask, bot) == has
    for text in ("shop xoa du lieu cua minh di", "chính sách bảo mật của shop thế nào",
                 "thong tin ca nhan cua toi co an toan ko", "please delete my data",
                 "what is your privacy policy", "do you share my phone number?"):
        assert U.asks_about_personal_data(text), text
    for text in ("cho em xin thông tin sản phẩm", "xoá đơn giúp em", "dầu xoa bóp còn không",
                 "send it to my address", ""):
        assert not U.asks_about_personal_data(text), text


def test_H22_G1_2_only_http_links_count_and_no_link_means_silence(d):
    assert say(d, text="chính sách bảo mật thế nào", chat="c0", bot=dict(BOT, ai_disclosure=0)) == REPLY
    for bad in ("", None, "ftp://a.vn/p", "javascript:alert(1)", "a.vn/p", "https://a.vn/a b",
                'https://a.vn/"x', "https://a.vn/'x", "https://a.vn/<x>", "https://", 7):
        assert U.clean_link(bad) == "", bad
        assert LINK not in say(d, text="please delete my data", bot=dict(BOT, privacy_link=bad))
    assert U.clean_link(" http://a.vn/p ") == "http://a.vn/p" and U.clean_link(LINK) == LINK
    exact = "https://a.vn/" + "p" * 287
    assert len(exact) == 300 and U.clean_link(exact) == exact
    assert U.clean_link(exact + "q") == exact  # cut at 300 first, judged after
    assert U.clean_link("x" * 299 + " https://a.vn") == ""


def test_H23_G14_G1_6_prompt_block_within_its_ceilings(d):
    plain = U.prompt_addendum(BOT)
    assert plain.startswith("\n") and "AI" in plain and BOT["name"] in plain and len(plain) <= 450
    assert "người thật" in plain and "link" not in plain and "chính sách" not in plain
    assert len(U.prompt_addendum({"name": "N" * 300})) <= 450 and "của shop" in U.prompt_addendum({})
    longest = "https://a.vn/" + "p" * 287
    linked = U.prompt_addendum(dict(BOT, privacy_link=longest))
    assert longest in linked and len(linked) <= 600 + len(longest) and linked.startswith(plain)
    assert U.prompt_addendum(dict(BOT, privacy_link="ftp://x")) == plain


def test_H24_G13_G1_8_forget_one_chat(d):
    clock = Clock()
    say(d, clock=clock), say(d, chat="c2", clock=clock)
    assert U.forget(d, "zalo", "oa1", "c1", now=clock) is True
    assert set(marks(d)) == {"zalo|oa1|c2"}
    assert say(d, clock=clock).startswith(VI) and say(d, chat="c2", clock=clock) == REPLY
    os.utime(os.path.join(d, U.SEEN_FILE), (1, 1))
    assert U.forget(d, "zalo", "oa1", "nobody", now=clock) is False
    assert os.path.getmtime(os.path.join(d, U.SEEN_FILE)) == 1  # no mark: no write
    empty = os.path.join(d, "empty")
    assert U.forget(empty, "zalo", "oa1", "c1") is False and not os.path.exists(empty)
    assert say(d, channel="", account="", chat="", clock=clock).startswith(VI)
    assert "||" in marks(d) and U.forget(d, "", None, "", now=clock) and "||" not in marks(d)


def test_G13_odd_values_mean_not_told_and_stale_marks_go_on_write(d):
    clock = Clock()
    put(d, json.dumps({"zalo|oa1|c1": "abc", "zalo|oa1|c2": None, "zalo|oa1|c3": True,
                       "zalo|oa1|c4": [1], "zalo|oa1|c5": clock.t + 5, "old": clock.t - 30 * DAY,
                       "young": clock.t - 30 * DAY + 1, "zalo|oa1|c6": 1e999, "junk": {"a": 1}}))
    for chat in ("c1", "c2", "c3", "c4", "c5", "c6"):
        assert say(d, chat=chat, clock=clock).startswith(VI), chat
    assert set(marks(d)) == {"zalo|oa1|c%d" % n for n in range(1, 7)} | {"young"}


def test_E_missing_broken_or_odd_file_means_not_told(d):
    for raw in ("{not json", "[1, 2]", "", "\"text\"", "{\"zalo|oa1|c1\": 17", "\xff\xfe"):
        put(d, raw)
        assert say(d).startswith(VI), raw
        assert isinstance(marks(d), dict) and say(d) == REPLY  # repaired by the write


def test_E_unwritable_state_still_replies(d):
    blocker = os.path.join(d, "a-file")
    open(blocker, "w").close()
    for bad in (blocker, os.path.join(blocker, "sub"), None, "bad\0dir"):
        assert say(bad) == VI + "\n\n" + REPLY, bad
        assert U.forget(bad, "zalo", "oa1", "c1") is False


def test_E_no_half_written_file_is_left(d):
    with open(os.path.join(d, U.SEEN_FILE + ".tmp"), "w") as handle:
        handle.write("{\"zalo|oa1|c1\": 17")  # leftover of a power cut
    say(d), say(d, chat="c2")
    assert os.listdir(d) == [U.SEEN_FILE] and len(marks(d)) == 2


def test_E_many_chats_at_once_keep_all_marks(d):
    def worker(n):
        for i in range(25):
            say(d, chat="t%d-%d" % (n, i), clock=time.time)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert len(marks(d)) == 200


def test_E_G11_bot_without_name_or_fields_still_reads_well(d):
    for bot in ({}, None, {"name": "  "}, {"name": None}):  # old record: all five fields missing
        assert say(d, bot=bot, chat=repr(bot)) == U.NOTICE["vi"].replace("{shop}", "shop") + "\n\n" + REPLY
    assert "{" not in say(d, bot={}, chat="x", text="are you a bot?")


def test_P_file_holds_only_chat_key_and_time(d):
    say(d, text="Em tên Lan, sđt 0900000000, bạn là người hay máy?", chat="u-77")
    raw = open(os.path.join(d, U.SEEN_FILE), encoding="utf-8").read()
    assert json.loads(raw) == {"zalo|oa1|u-77": Clock().t}
    assert "Lan" not in raw and "0900" not in raw and "Nến" not in raw


def test_C_file_written_by_1_175_is_read_and_extended_in_the_same_shape(d):
    clock = Clock(1_767_300_000.0)
    put(d, '{"zalo|oa1|u1": 1767225600.5, "telegram|bot9|42": 1767225600,\n "messenger|pg|Nguyễn": 1767000000.25}')
    assert say(d, chat="u1", clock=clock) == REPLY
    assert say(d, channel="telegram", account="bot9", chat="42", clock=clock) == REPLY
    assert say(d, chat="u2", clock=clock).startswith(VI)
    raw = open(os.path.join(d, U.SEEN_FILE), "rb").read().decode("utf-8")
    assert json.loads(raw) == {"zalo|oa1|u1": 1767225600.5, "telegram|bot9|42": 1767225600,
                               "messenger|pg|Nguyễn": 1767000000.25, "zalo|oa1|u2": clock.t}


def test_C_wording_check_endpoint_body(d):
    assert U.wording_check_response("", vi) == {"ok": True, "valid": True, "reason": ""}
    assert U.wording_check_response("Trợ lý AI của {shop} đây ạ", vi)["valid"] is True
    bad = U.wording_check_response("Bé Mộc xin nghe ạ", vi)
    assert bad == {"ok": True, "valid": False, "reason": U.wording_reason(U.MISSING, vi)}
    assert U.wording_check_response("Bé Mộc xin nghe ạ", en)["reason"] == U.wording_reason(U.MISSING, en)


def test_C_G1_1_G10_owner_sentence_one_line_cut_at_300(d):
    assert U.clean_text("  Trợ lý\n\n AI \t của\r\n{shop}  ") == "Trợ lý AI của {shop}"
    assert U.clean_text("a" * 300) == "a" * 300 and U.clean_text("a" * 301) == "a" * 300
    assert U.clean_text(None) == "" and U.clean_text(12) == "12"
    assert U.usable_custom_text("Trợ lý AI\ncủa {shop}") == "Trợ lý AI của {shop}"  # edit: saved clean
    assert U.usable_custom_text("Bé Mộc xin nghe ạ") == ""  # new bot: stored empty, default used
    assert U.usable_custom_text("x" * 298 + " AI ạ") == ""  # "AI" fell past the 300 cut


def test_C_env_switch_stops_insertion_and_prompt_only(d):
    bot = dict(BOT, privacy_link=LINK)
    os.environ[U.TEST_SWITCH] = "1"
    try:
        assert say(d, text="bạn là người hay máy? xoá dữ liệu của em", bot=bot) == REPLY
        assert U.prompt_addendum(bot) == "" and marks(d) is None
        assert U.check_wording("Bé Mộc xin nghe ạ") == U.MISSING and U.clean_link(LINK) == LINK
        assert U.clean_text("a\nb") == "a b" and U.forget(d, "zalo", "oa1", "c1") is False
        os.environ[U.TEST_SWITCH] = "0"  # only the exact value "1" switches off
        assert say(d, bot=bot).startswith(VI) and U.prompt_addendum(bot) != ""
        os.environ[U.TEST_SWITCH] = "1"
        assert U.forget(d, "zalo", "oa1", "c1") is True
    finally:
        del os.environ[U.TEST_SWITCH]


def test_B_budget_20000_chats_write_under_0_2s_and_no_write_when_nothing_to_do(d):
    clock = Clock()
    put(d, json.dumps({"zalo|oa1|user-%012d" % i: clock.t - i for i in range(20000)}))
    path = os.path.join(d, U.SEEN_FILE)
    os.utime(path, (5, 5))
    assert say(d, chat="user-%012d" % 7, clock=clock) == REPLY  # told, asks nothing
    assert say(d, chat="new", bot=dict(BOT, ai_disclosure=False), clock=clock) == REPLY
    assert os.path.getmtime(path) == 5 and os.listdir(d) == [U.SEEN_FILE]  # file untouched
    start = time.process_time()
    assert say(d, chat="new", clock=clock).startswith(VI)
    spent = time.process_time() - start
    assert spent < 0.2, spent
    assert len(marks(d)) == 20001


def test_G2_three_call_sites_get_the_same_text(d):
    bot = dict(BOT, privacy_link=LINK)
    results = set()
    for site in ("auto-reply", "owner-asks-ai", "staff-relay"):
        room = os.path.join(d, site)
        results.add(say(room, text="xoá dữ liệu của em nhé", bot=bot, separator="[[tach]]"))
    assert len(results) == 1


# ---- added 23/12/2026: sentences are kept one topic per list, split on "|"

def wrong(check, lines, expected):
    return [line for line in lines.split("|") if check(line) != expected]


def test_H11_more_ways_to_ask_human_or_machine(d):
    assert wrong(U.asks_if_human, (
        "bạn có phải người không|bạn là con người à|người thật?|bạn là máy|mày là bot|đang chat với bot à|"
        "có người thật ở đó không|có người ở đó không|co phai tro ly ai khong|real person?|"
        "is this automated?|are you an automated system?|you a bot?|bot phải không|bot phải không em|"
        "robot đúng không|chat bot?|chat bot à|bạn là robot chứ|đây là bot|shop ơi bot à|"
        "shop dùng bot hả|dùng AI trả lời à|nói chuyện với máy à|bạn là bot bán hàng hả|bạn là chatgpt à|"
        "có người trực không|máy rep hả shop|người hay máy đấy|page trả lời tự động à|may tra loi ha|"
        "bạn không phải người à|Hi shop. Người thật hay máy vậy?|bot or human?|human?|are you ai|"
        "are these automated replies?|Is there a real person there?|you're not a bot right|"
        "Is a bot answering me?|cho hỏi mình đang nhắn với máy à|tin nhắn này tự động à|"
        "có ai thật ở đây không hay toàn bot|có ai thật ở đây không|can i speak to a human"), True) == []


def test_H12_typed_marks_carry_meaning(d):
    assert wrong(U.asks_if_human, (
        "bột?|bột à|bớt ạ|bớt hả shop|bốt?|mấy?|mấy hả|có phải bớt không shop|là bột à|máy hả|máy à|máy?|"
        "là mấy à|cần 3 bớt 1 nha|bốt này size mấy|đây có phải máy đo huyết áp không"), False) == []
    assert wrong(U.asks_if_human, "bot a|co phai bot k|Bạn là máy à|có phải máy trả lời không", True) == []
    assert say(d, text="bớt ạ", bot=dict(BOT, ai_disclosure=False)) == REPLY


def test_H12_goods_and_people_who_are_not_the_bot(d):
    assert wrong(U.asks_if_human, (
        "đây có phải máy giặt không|chatbot bên shop giá bao nhiêu|shop có bán chatbot không|có robot không|"
        "máy này có trả lời tự động không|có ai ở shop không|có ảnh người thật không shop|còn máy không|"
        "em là người nhận hàng|bạn là người Hà Nội à|bạn là chủ shop à|có người mua chưa|"
        "is this an automatic watch|how much is this machine|are you the owner|are you open"), False) == []


def test_H15_G8_english_first_messages_get_the_english_notice(d):
    assert wrong(U.guess_language, (
        "hello|Hello!|hi|HI|hi!|do u ship to Singapore|Hi there|Hi, can I order the red candle|Good morning|Good evening|open today?|"
        "I like it|is it available|What sizes do you have|I\u2019d like to order|Any discount?|"
        "Do you have a shop in Hanoi?|Can I pay by card|Thanks"), "en") == []
    assert wrong(U.guess_language, (
        "can mua do nay|gia the nao|do nay con khong|hi shop|hi ad|hello shop|ok shop|ban do gi|alo|co ship ko|inbox gia|"
        "size m con ko|thanks shop|to do bao nhieu|order 1 cai|toi can an|Hello, còn hàng không"), "vi") == []
    assert say(d, text="hello").startswith(EN) and say(d, text="hi shop", chat="c2").startswith(VI)


def test_H16_G9_every_accepted_way_of_saying_ai_can_also_be_denied(d):
    for term in ("bot", "chatbot", "robot", "AI", "A.I", "trợ lý AI", "trợ lý ảo", "trợ lí ảo", "tro ly ao",
                 "trợ lý tự động", "trả lời tự động", "tin nhắn tự động", "máy trả lời", "máy tự trả lời",
                 "hệ thống tự động", "trí tuệ nhân tạo"):
        assert U.check_wording("Đây là %s của {shop} ạ" % term) == U.OK, term
        for denial in ("em không phải %s ạ", "em chẳng phải là %s", "em không là %s", "ở đây không có %s nào"):
            assert U.check_wording(denial % term) == U.DENIAL, denial % term
    for term in ("bot", "AI assistant", "virtual assistant", "automated system", "automatic message",
                 "automatic assistant", "machine", "machine assistant", "chatbot", "robot"):
        assert U.check_wording("This is a %s of {shop}" % term) == U.OK, term
        for denial in ("I'm not a %s", "this is not a %s", "you are not talking to a %s"):
            assert U.check_wording(denial % term) == U.DENIAL, denial % term


def test_H16_other_denials_get_the_denial_reason(d):
    assert wrong(U.check_wording, (
        "em không phải máy ạ|em là con người ạ|we are real people|người thật trả lời, không bot|"
        "Bạn không nói chuyện với máy đâu ạ|Bạn đang chat với người thật|bên em không dùng bot|"
        "Tin này không phải do AI trả lời|đừng nghĩ em là bot nhé|You are talking to a real person|"
        "no bots here|Trợ lý AI của {shop} đây nhưng ở đây không có bot nào"), U.DENIAL) == []
    assert U.wording_check_response("em không phải máy ạ", vi)["reason"] == U.wording_reason(U.DENIAL, vi)


def test_G9_H19_sentences_owners_already_use_stay_valid(d):
    honest = ("Đây là máy trả lời của {shop}|hệ thống tự động của {shop}|Trợ lí ảo của {shop} ạ|"
              "Automated system of {shop}|Automatic message from {shop}|automatic assistant|"
              "I am a machine assistant of {shop}|This is a machine|Tin nhắn tự động từ {shop}|"
              "Trợ lý AI của {shop}, không dùng bot gọi điện làm phiền ạ|"
              "AI assistant of {shop}. We don't use bots to call you|"
              "I'm an AI, not a real person|Em không phải là con người, em là trợ lý ảo|"
              "Em là bot của {shop}, muốn gặp người thật thì nhắn ạ")
    assert wrong(U.check_wording, honest, U.OK) == []
    for n, text in enumerate(honest.split("|")):
        out = say(d, bot=dict(BOT, ai_disclosure_text=text), chat=str(n))
        assert out == text.replace("{shop}", BOT["name"]) + "\n\n" + REPLY
    assert wrong(U.check_wording, "Bột mì {shop} xin nghe|{shop} bán máy khoan|Em là người của shop|"
                 "We sell machines|{shop} không phải lúc nào cũng rảnh", U.MISSING) == []


def test_H21_more_ways_to_ask_about_ones_own_data(d):
    assert wrong(U.asks_about_personal_data, (
        "gỡ số điện thoại của tôi|thông tin của tôi có bị lộ không|dữ liệu của em ở đâu|"
        "bảo mật dữ liệu thế nào|ngừng dùng thông tin của tôi|đừng lưu số của tôi|sao shop có số của tôi|"
        "xoá tài khoản của em|xoa thong tin|xoá thông tin|xóa hết thông tin|gỡ sdt|privacy|my data|"
        "delete my account|cho em xem thông tin shop lưu về em|sửa số điện thoại của em|"
        "shop đang giữ thông tin gì của em|tôi phản đối việc dùng số của tôi để quảng cáo|"
        "tôi không đồng ý cho dùng thông tin của tôi|lấy số em ở đâu ra vậy|chính sách quyền riêng tư|"
        "tôi không muốn shop giữ số điện thoại|xoá đoạn chat này|xoá lịch sử chat của em|"
        "what address do you have on file for me?|don't use my address|how did you get my number|stop using my data|is my info safe|what do you know about me"), True) == []


def test_H21_order_details_and_product_information_are_not_data_questions(d):
    assert wrong(U.asks_about_personal_data, (
        "thông tin của em nè: Lan, 0912345678|thông tin cá nhân của em nè: Lan, 0912345678|"
        "xin số điện thoại của shop|số tài khoản của shop là gì|sữa của em đâu|lọ này bao nhiêu|"
        "lấy số của em 0912345678 để ship nhé|xoá đơn giúp em, sđt em là 0912345678|size của em là gì|"
        "thông tin sản phẩm ở đâu|xoá thông tin sản phẩm trong giỏ|here is my number 0912345678|"
        "use my address on file 12 Le Loi|giao về địa chỉ của em như lần trước|privacy screen for iphone"), False) == []


def test_H13_G6_plain_words_for_people_who_do_not_know_ai_and_no_guess_at_anh(d):
    # The sentences customers of 1.177.0 already read, kept until the owner approves new ones.
    assert "trợ lý AI" in U.NOTICE["vi"] and U.LINK_LINE["vi"] == "Cách shop giữ thông tin của anh chị: {link}"
    assert U.LINK_LINE["en"] == "How the shop protects your information: {link}"


def test_H6_same_letters_inside_a_product_answer_are_not_the_notice(d):
    bot = dict(BOT, ai_disclosure_text="bot")
    answer = "Dạ shop còn con robot và cuốn sách dạy làm bot ạ"
    assert say(d, answer, bot=bot) == "bot\n\n" + answer
    assert say(d, "Bên em có bot. Dạ 95k", bot=bot, chat="c2").startswith("bot\n\n")
    linked = dict(bot, privacy_link=LINK)
    for n, sep in enumerate(("", "[[tach]]")):  # a draft going through again gains nothing
        draft = say(d, bot=linked, chat="d%d" % n, separator=sep, delivered=False)
        assert say(d, draft, bot=linked, chat="d%d" % n, separator=sep) == draft


def test_E_two_turns_per_chat_from_8_threads_lose_no_mark(d):
    repeated = []

    def worker(n):
        for i in range(15):
            say(d, chat="t%d-%d" % (n, i), clock=time.time)
            if say(d, chat="t%d-%d" % (n, i), clock=time.time) != REPLY:
                repeated.append((n, i))

    for _ in range(3):
        put(d, "{}")
        threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
        [t.start() for t in threads], [t.join() for t in threads]
        assert repeated == [] and len(marks(d)) == 120


def test_E_mark_survives_when_another_program_holds_the_file(d):
    def refuse(*_args, **_kw):
        raise PermissionError("held")

    say(d, chat="old")
    swap, U.os.replace = U.os.replace, refuse
    try:
        assert say(d, chat="c1").startswith(VI) and say(d, chat="c1") == REPLY
        assert U.forget(d, "zalo", "oa1", "old", now=Clock()) is False
        assert set(marks(d)) == {"zalo|oa1|old"}
    finally:
        U.os.replace = swap
    U.open = refuse  # unreadable for a moment: the marks inside must not be wiped
    try:
        assert say(d, chat="c2").startswith(VI)
    finally:
        del U.open
    assert say(d, chat="c3").startswith(VI)
    assert set(marks(d)) == {"zalo|oa1|c1", "zalo|oa1|c2", "zalo|oa1|c3"}  # "old" stays forgotten


def test_G9_H16_denying_a_named_kind_of_bot_is_fine_only_after_admitting_ai(d):
    assert wrong(U.check_wording, (
        "Trợ lý AI của {shop}, không phải bot spam|Trợ lý AI của {shop}, không phải bot gọi điện|"
        "Trợ lý AI của {shop}, không phải bot lừa đảo|Em là AI của {shop}, không phải robot vô cảm đâu ạ|"
        "Không phải bot spam đâu ạ, em là trợ lý AI của {shop}|AI assistant of {shop}, not a spam bot|"
        "Dạ em là trợ lý AI của {shop}. Đang chat với người thật thì em sẽ báo|"
        "AI assistant of {shop}. If you are talking to a real person I will tell you"), U.OK) == []
    assert wrong(U.check_wording, (
        "không phải bot spam đâu, em là người thật|Trợ lý AI của {shop}, không phải bot spam mà là người thật|"
        "em là AI, à không, em không phải bot|Em là trợ lý AI, không phải bot|không phải bot spam ạ|"
        "Em là trợ lý AI, không phải bot tự động|Em là trợ lý AI, không phải bot AI|not a spam bot|"
        "I'm an AI, not an automated bot|Em là trợ lý AI, bạn đang chat với người thật"), U.DENIAL) == []


CHECKS = (U.asks_if_human, U.asks_about_personal_data, U.check_wording, U.guess_language)


def slowest(texts):
    worst = (0, "", "")
    for text in texts:
        for check in CHECKS:
            spent = []
            for _ in range(3):  # best of three: a busy machine is not a slow pattern
                start = time.process_time()
                check(text)
                spent.append(time.process_time() - start)
                if spent[-1] < 0.05:
                    break
            worst = max(worst, (min(spent), check.__name__, text[:40]))
    return worst


def test_B_no_crafted_8000_character_message_is_slow(d):
    patterns = [v.pattern for v in vars(U).values() if isinstance(v, re.Pattern)]
    patterns += [p.pattern for t in (U._DATA_CHAINS, U._LOOSE_DATA_CHAINS) for row in t for p in row]
    words = sorted({w for p in patterns for w in re.findall(r"[a-z']+", re.sub(r"\\.", " ", p))})
    words += "đừng dừng lưu số của em thông tin máy bớt người không phải là AI . ? , : 0 09 - '".split()
    pick = random.Random(8000)
    units = [" ", "\t", "\n", "\n ", ".", "?", "a.", "á ", "á", "dung ", "dừng lưu số ", "cap dung ",
             "không dùng ", "how have my ", "khong cho luu so ", *(w + " " for w in words)]
    units += [pick.choice((" ", " ", ". ", ",")).join(pick.choices(words, k=pick.randint(2, 5)))
              + pick.choice((" ", ". ", "\n")) for _ in range(500)]
    texts = [(u * (8000 // len(u) + 1))[:7996] + pick.choice(("", " zz", "?")) for u in units]
    texts += [" ".join(pick.choices(words, k=3000))[:8000] for _ in range(50)]  # nothing repeats
    worst = slowest(texts)
    assert worst[0] < 0.05, ascii(worst)


def test_B_whole_insertion_with_20000_characters_under_0_2s(d):
    bot = dict(BOT, privacy_link=LINK, ai_disclosure_text="bot " * 70)
    for n, unit in enumerate(("dung ", " ", "\n", "how have my ", "bot ", "bot. ", "á ")):
        long = (unit * 20000)[:20000]
        start = time.process_time()
        say(d, "Dạ" + long + "ạ", long, bot, chat=str(n))
        assert time.process_time() - start < 0.2, unit


def test_H10_H21_question_found_anywhere_in_a_long_message(d):
    talk = "em mua hai hũ nến quế giá 95k gửi về Hà Nội, sđt 0912345678 nhé. "
    for filler in (talk * 60, talk.replace(". ", " ").replace(",", "") * 60):
        for ask, check in (("có phải bot trả lời không", CHECKS[0]), ("shop là người hay máy", CHECKS[0]),
                           ("xoá thông tin của em đi", CHECKS[1])):
            assert not check(filler)
            for text in (ask + ". " + filler * 2, filler + " " + ask + " " + filler, filler * 2 + " " + ask):
                assert len(text) > 7500 and check(text), ask


if __name__ == "__main__":
    failed = 0
    tests = sorted((n, f) for n, f in globals().items() if n.startswith("test_"))
    for name, test in tests:
        with tempfile.TemporaryDirectory() as room:
            try:
                test(room)
            except Exception:
                failed += 1
                print("FAIL", name, ascii(traceback.format_exc()))
    print("%d tests, %d failed" % (len(tests), failed))
    sys.exit(1 if failed else 0)
