"""Tests for the duplicate post guard (server/post_guard.py), through register(ctx) and its two hooks."""
import builtins
import importlib.util
import json
import os
import tempfile
import threading
import time
import unicodedata
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "system", "plugins", "chong-dang-trung")
spec = importlib.util.spec_from_file_location("guard_plugin", os.path.join(os.path.dirname(os.path.dirname(HERE)), "server", "post_guard.py"))
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)

START = time.mktime((2026, 12, 23, 8, 0, 0, 0, 0, -1))  # the 8 o'clock schedule of example 1
DAY, HOLD = 24 * 3600, 15 * 60
POST = "Mẻ gốm men rạn vừa ra lò sáng nay, mời cả nhà ghé xem #gomsu"
LONG = "Mẻ gốm men rạn vừa ra lò sáng nay, mời cả nhà ghé xưởng xem tận tay và chọn một chiếc bình thật ưng ý nhé #gomsu"
OK, FAIL = {"id": "1234_5678"}, {"successful": False, "error": "timeout"}


def fb(text=POST, page="111", **more):
    return dict({"page_id": page, "message": text}, **more)


class Rig:
    def __init__(self, folder, start=START):
        self.data_dir, self.now, self.hooks = folder, start, {}
        plugin.register(self, clock=lambda: self.now)

    def register_hook(self, name, fn):
        self.hooks[name] = fn

    def pre(self, tool, args, turn="chat"):
        out = self.hooks["pre_tool_call"](tool_name=tool, args=args, mode="full", vault_root="v", turn=turn, new=1)
        return out["deny"] if isinstance(out, dict) and isinstance(out.get("deny"), str) and out["deny"] else None

    def post(self, tool, args, result=None, turn="chat", denied=False):
        return self.hooks["post_tool_call"](tool_name=tool, args=args, mode="full", vault_root="v", turn=turn,
                                            result=result, denied=denied, new=1)

    def run(self, tool, args, result=OK, turn="chat"):
        deny = self.pre(tool, args, turn)
        self.post(tool, args, result, turn, denied=bool(deny))
        return deny

    def book(self):
        with open(os.path.join(self.data_dir, "da-dang.json"), encoding="utf-8") as handle:
            return json.load(handle)


class GuardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.rig = tmp.name, Rig(tmp.name)

    def test_H1_text_of_20_chars_is_a_post_19_is_not(self):
        nineteen, twenty = "a" * 9 + " " + "b" * 9, "a" * 10 + " " + "b" * 9
        for text in (nineteen, nineteen + "   #tag #another_tag", "#only #hashtags #here #and #there"):
            self.assertIsNone(self.rig.run("fb_page_post", fb(text)))
            self.assertIsNone(self.rig.run("fb_page_post", fb(text)), text)
        self.assertIsNone(self.rig.run("fb_page_post", fb(twenty)))
        self.assertTrue(self.rig.run("fb_page_post", fb(twenty)))

    def test_H2_comments_replies_messages_edits_reads_never_blocked(self):
        calls = [("FACEBOOK_CREATE_COMMENT", {"object_id": "1_2", "message": POST}),
                 ("INSTAGRAM_POST_IG_COMMENT_REPLIES", {"ig_comment_id": "5", "message": POST}),
                 ("THREADS_CREATE_POST", {"text": POST, "reply_to_id": "77"}),
                 ("TWITTER_CREATION_OF_A_POST", {"text": POST, "reply_in_reply_to_tweet_id": "8"}),
                 ("FACEBOOK_SEND_MESSAGE", {"recipient_id": "3", "message": POST}),
                 ("GMAIL_SEND_EMAIL", {"to": "a@b.c", "body": POST}), ("zalo_send_message", {"text": POST}),
                 ("FACEBOOK_UPDATE_POST", fb()), ("FACEBOOK_DELETE_POST", fb()), ("FACEBOOK_GET_POST", fb()),
                 ("TWITTER_RECENT_SEARCH", {"text": POST}), ("INSTAGRAM_GET_USER_INSIGHTS", {"description": POST}),
                 ("FACEBOOK_UPLOAD_PHOTO", {"page_id": "111", "url": "https://x/y.jpg"}),
                 ("FACEBOOK_UPDATE_PAGE_COVER", fb()), ("Read", {"file_path": "a.md", "content": POST})]
        for tool, args in calls:
            for _ in range(30):  # example 3: thirty identical replies
                self.assertIsNone(self.rig.run(tool, args), tool)
        self.assertFalse(os.listdir(self.dir))

    def test_H3_same_post_despite_case_spacing_accents_hashtags_but_not_across_channels(self):
        self.assertIsNone(self.rig.run("fb_page_post", fb(), turn="lich"))
        same = [POST.upper(), POST.replace(" ", "  \n\t"), unicodedata.normalize("NFD", POST),
                POST.replace("#gomsu", "#gốm"), "#moi " + POST + " #gom #men"]
        for text in same:
            self.assertTrue(self.rig.run("fb_page_post", fb(text)), text)
        self.assertTrue(self.rig.run("fb_page_photo", {"page_id": "111", "caption": POST}))
        self.assertIsNone(self.rig.run("fb_page_post", fb(page="222")))
        self.assertIsNone(self.rig.run("THREADS_CREATE_POST", {"text": POST}))
        self.assertIsNone(self.rig.run("fb_page_post", fb(POST.replace("sáng nay", "chiều nay"))))

    def test_H4_G9_blocked_through_24h_then_free_and_window_restarts(self):
        self.rig.run("fb_page_post", fb())
        self.rig.now = START + DAY
        self.assertTrue(self.rig.run("fb_page_post", fb()))
        self.rig.now = START + DAY + 1
        self.assertIsNone(self.rig.run("fb_page_post", fb()))
        self.rig.now = START + 2 * DAY + 1
        self.assertTrue(self.rig.run("fb_page_post", fb()), "counted from the new post")

    def test_H5_G2_exactly_one_of_two_simultaneous_calls_passes(self):
        for rnd in range(10):  # 2 threads x 10 rounds: see thu_con_so.py
            gate, passed = threading.Barrier(2), []

            def worker(who, rnd=rnd, gate=gate, passed=passed):
                gate.wait()
                if self.rig.pre("fb_page_post", fb(page=str(rnd)), turn=who) is None:
                    passed.append(who)
            pool = [threading.Thread(target=worker, args=(who,)) for who in ("lich", "chat")]
            [t.start() for t in pool] and [t.join() for t in pool]
            self.assertEqual(len(passed), 1, rnd)
        self.assertIn("right now", self.rig.pre("fb_page_post", fb(page="0"), turn="third"))

    def test_H6_G9_failure_frees_at_once_abandoned_hold_frees_at_15_minutes(self):
        self.assertIsNone(self.rig.run("FACEBOOK_CREATE_PHOTO_POST", fb(), result=FAIL))  # example 4
        self.assertIsNone(self.rig.pre("fb_page_post", fb(), turn="lich"))  # then the holder vanishes
        self.rig.now = START + HOLD - 1
        self.assertTrue(self.rig.pre("fb_page_post", fb(), turn="chat"))
        self.rig.now = START + HOLD
        self.assertIsNone(self.rig.pre("fb_page_post", fb(), turn="chat"))
        self.rig.post("fb_page_post", fb(), "ERROR late", turn="lich")  # the old holder owns nothing now
        self.assertTrue(self.rig.pre("fb_page_post", fb(), turn="third"))
        self.rig.post("fb_page_post", fb(), OK, turn="chat")
        self.rig.now = START + HOLD + DAY
        self.assertTrue(self.rig.pre("fb_page_post", fb(), turn="third"))

    def test_H7_G11_only_a_clear_failure_frees_the_slot(self):
        failed = ["ERROR: timeout", FAIL, {"error": {"code": 190}}, {"success": False}, json.dumps(FAIL)]
        unclear = [OK, None, "", "Da dang xong", {"successful": False, "id": "1234_5678"},
                   {"error": {"code": 1}, "id": 9}, [], 12, json.dumps(OK), {"successful": True, "data": {"error": "x"}}]
        for n, result in enumerate(failed + unclear):
            self.assertIsNone(self.rig.run("fb_page_post", fb(page=str(n)), result=result))
            again = self.rig.pre("fb_page_post", fb(page=str(n)), turn="lich")
            self.assertEqual(again is None, n < len(failed), repr(result))

    def test_H8_container_is_not_a_post_and_failed_publish_can_be_redone(self):
        box, pub = "INSTAGRAM_POST_IG_USER_MEDIA", "INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH"
        args = {"ig_user_id": 9, "caption": POST, "image_url": "https://x/y.jpg"}
        made = {"successful": True, "data": {"id": "c1"}}
        self.assertIsNone(self.rig.run(box, args, made))
        self.assertIn("right now", self.rig.run(box, args, made, turn="lich"))
        self.assertIsNone(self.rig.run(pub, {"ig_user_id": 9, "creation_id": "c1"}, FAIL))
        self.assertIsNone(self.rig.run(box, args, {"data": {"id": "c2"}}, turn="lich"), "redo at once")
        self.assertIsNone(self.rig.run(pub, {"ig_user_id": 9, "creation_id": "c2"}, FAIL, turn="lich"))
        self.assertIsNone(self.rig.run(pub, {"ig_user_id": 9, "creation_id": "c2"}, OK, turn="lich"), "retry")
        self.rig.now = START + DAY
        self.assertIn("already live", self.rig.run(box, args, made))
        other = dict(args, ig_user_id=10)  # a container nobody publishes holds for 15 minutes, not 24 hours
        self.rig.now = START
        self.assertIsNone(self.rig.run(box, other, made))
        self.rig.now = START + HOLD
        self.assertIsNone(self.rig.run(box, other, made, turn="lich"))

    def test_H12_scheduled_post_counts_from_the_scheduling_call(self):
        later = fb(published=False, scheduled_publish_time=int(START) + 7 * DAY)
        self.assertIsNone(self.rig.run("fb_page_post", later))
        self.rig.now = START + DAY
        self.assertIn("already live or scheduled", self.rig.run("fb_page_post", fb()))
        self.rig.now += 1
        self.assertIsNone(self.rig.run("fb_page_post", fb()))
        draft = fb(page="222", published=False)
        self.assertIsNone(self.rig.run("fb_page_post", draft) or self.rig.run("fb_page_post", draft), "a draft")

    def test_H9_one_duplicate_blocks_the_whole_batch_and_reserves_nothing(self):
        self.rig.run("THREADS_CREATE_POST", {"text": POST})
        twin = {"tool_slug": "THREADS_CREATE_POST", "arguments": {"text": POST}}
        fresh = {"tool_slug": "FACEBOOK_CREATE_POST", "arguments": fb(LONG)}
        deny = self.rig.run("COMPOSIO_MULTI_EXECUTE_TOOL", {"tools": [fresh, twin]})
        self.assertIn("Item 2 of this call (THREADS_CREATE_POST)", deny)
        self.assertIsNone(self.rig.pre("FACEBOOK_CREATE_POST", fb(LONG)), "item 1 kept no slot")
        fresh["arguments"] = fb(LONG, page="9")
        self.assertIn("in this same call", self.rig.pre("X", {"tools": [fresh, fresh]}) or "", "not another job")

    def test_H9_batch_results_are_settled_item_by_item(self):
        items = [{"tool_slug": "FACEBOOK_CREATE_POST", "arguments": fb(page=str(n))} for n in range(2)]
        result = {"successful": True, "data": {"results": [{"response": FAIL}, {"response": {"data": OK}}]}}
        self.assertIsNone(self.rig.run("COMPOSIO_MULTI_EXECUTE_TOOL", {"tools": items}, result))
        self.assertIsNone(self.rig.pre("FACEBOOK_CREATE_POST", fb(page="0")))
        self.assertTrue(self.rig.pre("FACEBOOK_CREATE_POST", fb(page="1")))

    def test_H10_G7_G8_messages_say_what_happened_in_english_within_2000_chars(self):
        self.rig.run("fb_page_post", fb(LONG, page="Gốm Nhà Mây"), turn="lich")
        self.rig.now = START + 3600
        live = self.rig.pre("fb_page_post", fb(LONG, page="Gốm Nhà Mây"))
        self.rig.pre("THREADS_CREATE_POST", {"text": LONG}, turn="lich")
        busy = self.rig.pre("THREADS_CREATE_POST", {"text": LONG})
        start = " ".join(w for w in LONG.lower().split() if not w.startswith("#"))[:80]
        self.assertEqual(len(start), 80)
        self.assertEqual(self.rig.book()["posts"].popitem()[1]["preview"], start)
        self.assertNotIn("ưng ý", json.dumps(self.rig.book(), ensure_ascii=False), "the whole post is not kept")
        for text, channel, when in ((live, "facebook", START), (busy, "threads", START + 3600)):
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(when))
            for part in (stamp, f'"{start}"', "on " + channel, "not an error", "do not reword it", "not yours"):
                self.assertIn(part, text)
            self.assertLessEqual(len(text), 2000)
        self.assertTrue("mark this post as posted" in live and 'page or account "gốm nhà mây"' in live, live)
        self.assertTrue("Wait for the other job's result" in busy and "Wait for the other job" not in live, busy)
        huge = fb(page="p" * 5000)
        self.rig.run("mcp__" + "T" * 5000 + "__fb_page_post", huge)
        self.assertLessEqual(len(self.rig.pre("fb_page_post", huge)), 2000)

    def test_H11_a_denied_call_is_never_counted_as_posted(self):
        self.assertIsNone(self.rig.pre("fb_page_post", fb(), turn="t"))
        self.assertTrue(self.rig.run("fb_page_post", fb(), turn="t"), "our own denial, same arguments and turn")
        self.assertTrue(self.rig.pre("fb_page_post", fb(), turn="lich"), "the first caller still holds the slot")
        self.rig.post("fb_page_post", fb(), None, turn="lich", denied=True)
        self.rig.post("fb_page_post", fb(), None, turn="t", denied=True)  # another rule denied the holder
        self.assertIsNone(self.rig.pre("fb_page_post", fb(), turn="lich"))

    def test_G1_odd_arguments_and_results_never_raise(self):
        odd = [None, [], "text", 7, {}, {"message": None}, {"message": ["a"]}, {"tools": [None, 3, {}, {"slug": 1}]},
               {"tools": "x"}, {"tool_slug": 5, "arguments": 6}, {"message": {"text": POST}}, {1: 2, "message": 3}]
        for args in odd:
            for tool in ("fb_page_post", "FACEBOOK_CREATE_POST", None, 5, "COMPOSIO_MULTI_EXECUTE_TOOL"):
                for result in (None, "x", {}, [1], object()):
                    self.assertIsNone(self.rig.hooks["pre_tool_call"](tool_name=tool, args=args))
                    self.assertIsNone(self.rig.post(tool, args, result))
        self.assertIsNone(self.rig.hooks["pre_tool_call"]() or self.rig.hooks["post_tool_call"]())
        out = [self.rig.hooks["pre_tool_call"](tool_name="fb_page_post", args=fb(), mode="full") for _ in range(2)]
        self.assertIsNone(out[0])
        self.assertTrue(set(out[1]) == {"deny"} and isinstance(out[1]["deny"], str) and out[1]["deny"])
        self.rig.post("fb_page_album", fb(page="5"), object())  # no slot held: nothing to settle
        self.assertIsNone(self.rig.run("fb_page_album", fb(page="5"), object()))
        self.assertTrue(self.rig.pre("fb_page_album", fb(page="5")), "an unreadable result counts as posted")

    def test_G3_a_reloaded_plugin_and_a_restarted_server_see_the_same_book(self):
        self.rig.pre("fb_page_post", fb(), turn="lich")
        self.rig.run("fb_page_post", fb(page="222"), turn="lich")
        again = Rig(self.dir)
        self.assertIn("right now", again.pre("fb_page_post", fb()))
        self.assertIn("already live", again.pre("fb_page_post", fb(page="222")))
        again.post("fb_page_post", fb(), FAIL, turn="lich")  # the reloaded plugin settles the old hold
        self.assertIsNone(Rig(self.dir).pre("fb_page_post", fb()))

    def test_G4_batch_shapes(self):
        shapes = [{"tools": [{"tool_slug": "FACEBOOK_CREATE_POST", "arguments": fb()}]},
                  {"actions": [{"slug": "FACEBOOK_CREATE_POST", "params": fb()}]},
                  {"tools": ["junk", {"tool_slug": "X"}, {"action": "mcp__c__FACEBOOK_CREATE_POST", "input": fb()}]},
                  {"tool_slug": "FACEBOOK_CREATE_POST", "arguments": fb()}]
        self.assertIsNone(self.rig.run("COMPOSIO_MULTI_EXECUTE_TOOL", shapes[0]))
        for shape in shapes:
            self.assertTrue(self.rig.run("COMPOSIO_EXECUTE_TOOL", shape), shape)
        wrapper = {"message": LONG, "tools": [{"tool_slug": "FACEBOOK_GET_POST", "arguments": {}}]}
        self.assertIsNone(self.rig.run("FACEBOOK_CREATE_POST_BATCH", wrapper))
        self.assertIsNone(self.rig.run("FACEBOOK_CREATE_POST_BATCH", wrapper), "the wrapper name is not an action")

    def test_G5_every_text_and_account_field_is_read(self):
        for field in ("body", "caption", "content", "description", "message", "post_text", "text"):
            self.assertIsNone(self.rig.run("LINKEDIN_CREATE_LINKED_IN_POST", {field: field + POST}), field)
            self.assertTrue(self.rig.run("LINKEDIN_CREATE_LINKED_IN_POST", {field: field + POST}), field)
            self.assertIsNone(self.rig.run("TIKTOK_UPLOAD_VIDEO", {field: " "}))
        for field in ("account_id", "ig_user_id", "instagram_business_account_id", "location_id", "owner_id", "page",
                      "page_id", "profile_id", "user_id"):
            self.assertIsNone(self.rig.run("YOUTUBE_UPLOAD_VIDEO", {field: 42, "description": POST}), field)
            self.assertTrue(self.rig.run("YOUTUBE_UPLOAD_VIDEO", {field: "42", "description": POST}), field)
            self.assertIsNone(self.rig.run("YOUTUBE_UPLOAD_VIDEO", {field: 43, "description": POST}), field)
            self.rig.now += DAY + 1
        self.assertIsNone(self.rig.run("TIKTOK_UPLOAD_VIDEO", {"caption": POST}))
        self.assertTrue(self.rig.run("TIKTOK_PUBLISH_VIDEO", {"caption": POST}), "no account: the default one")

    def test_G6_channel_is_the_first_word_and_prefixes_are_stripped(self):
        tools = {"THREADS_CREATE_POST": "threads", "mcp__composio__FACEBOOK_CREATE_PHOTO_POST": "facebook",
                 "INSTAGRAM_POST_IG_USER_MEDIA": "instagram", "TIKTOK_UPLOAD_VIDEO": "tiktok", "X_CREATE_POST": "x",
                 "YOUTUBE_UPLOAD_VIDEO": "youtube", "LINKEDIN_CREATE_LINKED_IN_POST": "linkedin",
                 "TWITTER_CREATION_OF_A_POST": "twitter", "hub__fb_page_post": "facebook",
                 "fb_page_photo": "facebook", "fb_page_album": "facebook", "fb_page_video": "facebook"}
        for n, (tool, channel) in enumerate(tools.items()):
            args = {"text": POST, "user_id": n}
            self.assertIsNone(self.rig.run(tool, args, {"ok": 1}), tool)
            self.assertIn(f"on {channel} ", self.rig.pre(tool, args, turn="lich"), tool)
        self.assertEqual({e["platform"] for e in self.rig.book()["posts"].values()}, set(tools.values()))

    def test_G10_late_failure_does_not_undo_a_posted_entry(self):
        self.rig.run("fb_page_post", fb())
        self.rig.post("fb_page_post", fb(), "ERROR late")
        self.rig.post("fb_page_post", fb(), None, denied=True)
        self.assertTrue(self.rig.pre("fb_page_post", fb(), turn="lich"))

    def test_budget_10000_ordinary_calls_under_2_seconds_without_opening_a_file(self):
        calls = [("Read", {"file_path": "notes/plan.md"}), ("naota_web_search", {"query": "gia gom men ran"}),
                 ("mcp__c__FACEBOOK_CREATE_COMMENT", {"object_id": "1_2", "message": "Shop cảm ơn bạn nhiều nhé!"}),
                 ("fb_page_post", fb("Chào cả nhà")), ("vault_search", {"query": "lich dang", "limit": 20})]
        with mock.patch.object(builtins, "open", side_effect=AssertionError("opened a file")) as opened:
            began = time.perf_counter()
            for n in range(10_000):
                tool, args = calls[n % len(calls)]
                self.assertIsNone(self.rig.run(tool, args, "ok"))  # G10: the post hook stays off the disk too
            took = time.perf_counter() - began
        self.assertEqual((opened.call_count, os.listdir(self.dir)), (0, []))
        self.assertLess(took, 2.0)

    def test_legacy_book_written_by_1_175_blocks_by_channel_and_preview(self):
        start = " ".join(w for w in LONG.lower().split() if not w.startswith("#"))[:80]
        old = {"a1f3": {"t": START - 3600, "state": "done", "platform": "facebook", "slug": "fb_page_post", "preview": start},
               "9c0e": {"t": START - 60, "state": "pending", "platform": "threads", "slug": "T", "preview": start},
               "bad1": "junk", "bad2": {"t": "soon", "state": "done", "platform": "facebook", "preview": start},
               "bad3": {"t": START, "state": "lost", "platform": "facebook", "preview": start}, "bad4": {"t": START}}
        with open(os.path.join(self.dir, "da-dang.json"), "w", encoding="utf-8") as handle:
            json.dump(old, handle, ensure_ascii=False)
        self.assertIn("already live", self.rig.pre("fb_page_post", fb(LONG, page="any page")))
        self.assertIn("right now", self.rig.pre("THREADS_CREATE_POST", {"text": LONG}))
        self.assertIsNone(self.rig.pre("LINKEDIN_CREATE_LINKED_IN_POST", {"commentary": LONG}))
        book = self.rig.book()  # the same file now carries both shapes
        self.assertEqual((book["v"], len(book["old"]), len(book["posts"])), (2, 2, 1))
        fresh = Rig(self.dir, START - 60 + HOLD - 1)
        self.assertTrue(fresh.pre("fb_page_video", {"title": "Mẻ gốm mới", "caption": "Mời xem", "description": LONG}))
        self.assertTrue(fresh.pre("THREADS_CREATE_POST", {"title": "Mẻ gốm mới", "text": LONG}))
        self.assertTrue(fresh.pre("THREADS_CREATE_POST", {"text": LONG}))
        self.assertTrue(fresh.pre("LINKEDIN_CREATE_LINKED_IN_POST", {"commentary": LONG}, turn="lich"))
        fresh.now = START - 60 + HOLD
        self.assertIsNone(fresh.pre("THREADS_CREATE_POST", {"text": LONG}))
        fresh.now = START - 3600 + DAY
        self.assertTrue(fresh.pre("fb_page_video", {"description": LONG}))
        fresh.now += 1
        self.assertIsNone(fresh.pre("fb_page_video", {"description": LONG}))

    def twice(self, tool, first, second=None, result=OK):
        with tempfile.TemporaryDirectory() as folder:
            rig = Rig(folder)
            self.assertIsNone(rig.run(tool, first, result, turn={"from": "lich"}), tool)
            rig.now += 2 * HOLD
            return bool(rig.pre(tool, second or first, turn=None))

    def test_H3_title_and_side_description_do_not_make_a_new_post(self):
        tool, base = "YOUTUBE_UPLOAD_VIDEO", {"description": POST}
        self.assertTrue(self.twice(tool, base, dict(base, title="Mẻ gốm mới")))
        self.assertTrue(self.twice(tool, dict(base, title="Mẻ gốm mới"), dict(base, title="Gốm men rạn về rồi")))
        titled = {"title": "Cách chọn bình gốm men rạn", "description": "Mời xem"}
        self.assertTrue(self.twice(tool, titled))
        self.assertFalse(self.twice(tool, titled, dict(titled, title="Cách lau bình gốm men rạn")))
        self.assertTrue(self.twice("fb_page_post", fb(description="Xưởng gốm Nhà Mây ở Bát Tràng"), fb()))

    def test_H3_hashtag_runs_to_the_next_space(self):
        text = "Mẻ gốm vừa ra lò, mời cả nhà ghé xem "
        for tag in ("#gom-su", "#men.ran", "#gốm-sứ/2026 #a-b"):
            self.assertTrue(self.twice("fb_page_post", fb(text), fb(text + tag)), tag)

    def test_H1_H2_channels_not_named_and_look_alikes(self):
        for tool in ("PINTEREST_CREATE_PIN", "REDDIT_CREATE_REDDIT_POST", "WORDPRESS_CREATE_POST", "TUMBLR_POST_BLOG",
                     "GOOGLE_BUSINESS_PROFILE_CREATE_POST", "YOUTUBE_UPLOAD_VIDEO", "TIKTOK_UPLOAD_VIDEO"):
            self.assertTrue(self.twice(tool, {"title": "Gốm", "description": POST}), tool)
        for tool in ("FACEBOOK_UPLOAD_PHOTOS_BATCH", "FACEBOOK_UPLOAD_PHOTO", "NOTION_CREATE_NOTION_PAGE", "ACME_POST_TICKET",
                     "NOTION_CREATE_BLOG_POST", "FACEBOOK_CREATE_AD_CREATIVE", "GOOGLECALENDAR_CREATE_EVENT",
                     "GOOGLEDOCS_CREATE_DOCUMENT", "WORDPRESS_CREATE_DRAFT_POST", "SLACK_POST_MESSAGE"):
            self.assertFalse(self.twice(tool, {"title": "Gốm", "description": POST}), tool)
        self.assertFalse(self.twice("WORDPRESS_CREATE_POST", {"content": POST, "status": "draft"}))
        self.assertTrue(self.twice("YOUTUBE_UPLOAD_VIDEO", {"description": POST, "privacyStatus": "private", "publishAt": "x"}))

    def test_G11_failure_report_with_words_around_the_json(self):
        bad, good = json.dumps(FAIL), json.dumps(OK)
        for result in ("Tool failed: " + bad, bad + " (try later)", bad + "\n" + json.dumps({"log": "x"}),
                       {"successful": False, "session": {"id": "S"}}):
            self.assertFalse(self.twice("fb_page_post", fb(), result=result), result)
        for result in ("Tool failed: " + bad + "\n" + good, "Done {not json} " + good, "ERROR after posting " + good):
            self.assertTrue(self.twice("fb_page_post", fb(), result=result), result)

    def test_G12_long_results_are_quick_and_still_read_right(self):
        page = '<html><script>var a={"id":1,"error":"x"};</script>' + "<p style='x{y'>{{x}}</p>.a{b:c}" * 40_000
        fail, live = '{"successful": false, "error": "', json.dumps(OK)
        row = json.dumps([{"ok": 1, "x": ["y", {"z": "\\"}]}] * 40_000)[:-9]
        cases = [(page, True), ("ERROR " + page, False), (page + fail + 'x"}', False), (fail + page, False),
                 (json.dumps(dict(FAIL, error=page + live)), False), (page + live, True), ({"error": page}, False),
                 ('{"successful": false, "rows": ' + row, False), ('{"rows": ' + row + ', "error": {"code": 1', False),
                 ('{"id": "1_2", "rows": ' + row + ', "error": {"code": 1', True), ([page] * 2, True),
                 (json.dumps({"rows": [{"a": 1}] * 90_000, "successful": True, "id": "1_2"}), True),
                 (fail + "timeout while cal", False), ('{"error": {"code": 190, "message": "bad tok', False),
                 ('{"error": {"code": 190}, "id": "1_2", "x', True), ('{"successful": true, "error": "x', True),
                 ('{"successful": false, "user": {"id": "7"}, "error": {"id": "8", "x', False)]
        units = ("{", "[", "}", '"', "\\", " ", '{"', '{"a":', '{"a":[1,', '"\\', '{"a":"\\', '"user":{"a":', '{"a":1}\n', "<a ")
        cases += [(unit * (60_000 // len(unit)), True) for unit in units]
        for n, (result, blocked) in enumerate(cases):
            self.assertIsNone(self.rig.pre("fb_page_post", fb(page=str(n))))
            size, began = len(str(result)), time.perf_counter()
            self.rig.post("fb_page_post", fb(page=str(n)), result)
            self.assertLess(time.perf_counter() - began, 0.05 if size <= 60_000 else 0.2 * max(1, size / 1e6), n)
            self.assertEqual(bool(self.rig.pre("fb_page_post", fb(page=str(n)))), blocked, (n, str(result)[:40]))

    def test_H13_one_step_counts_24h_and_a_container_step_does_not(self):
        for tool in ("THREADS_CREATE_POST", "INSTAGRAM_PUBLISH_REEL", "INSTAGRAM_CREATE_POST"):
            self.assertTrue(self.twice(tool, {"caption": POST}), tool)
        for tool in ("INSTAGRAM_POST_IG_USER_MEDIA", "INSTAGRAM_CREATE_MEDIA_CONTAINER"):
            self.assertFalse(self.twice(tool, {"caption": POST}), tool)
        self.rig.run("THREADS_CREATE_POST", {"text": POST}, {"id": "c9"})  # looked like one step, was a container
        self.rig.run("THREADS_PUBLISH_POST", {"creation_id": "c9"}, FAIL)
        self.assertIsNone(self.rig.pre("THREADS_CREATE_POST", {"text": POST}), "H8: redo at once")

    def test_H8_container_id_is_found_among_other_ids(self):
        made = {"successful": True, "log": {"id": "L"}, "session": {"id": "S"},
                "data": {"results": [{"response": {"successful": True, "data": {"id": "C1"}}}]}}
        for n, result in enumerate((made, "Tool said: " + json.dumps(made), "container is ready")):
            args = {"ig_user_id": n, "caption": POST}
            self.assertIsNone(self.rig.run("INSTAGRAM_POST_IG_USER_MEDIA", args, result))
            self.rig.run("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH", {"ig_user_id": n, "creation_id": "C1"})
            self.rig.now += DAY
            self.assertIn("already live", self.rig.pre("INSTAGRAM_POST_IG_USER_MEDIA", args) or "", result)

    def test_G4_lower_case_action_in_a_batch_and_a_single_failed_item(self):
        def batch(name):
            return {"tools": [{"tool_slug": name, "arguments": fb()}]}
        failed = {"successful": True, "data": {"results": [{"response": FAIL}]}}
        self.assertIsNone(self.rig.run("COMPOSIO_MULTI_EXECUTE_TOOL", batch("facebook_create_photo_post"), failed))
        self.assertIsNone(self.rig.run("COMPOSIO_MULTI_EXECUTE_TOOL", batch("facebook_create_photo_post")))
        self.assertTrue(self.rig.run("COMPOSIO_MULTI_EXECUTE_TOOL", batch("FACEBOOK_CREATE_PHOTO_POST")))

    def test_G1_post_hook_arguments_may_differ_outside_the_text(self):
        for tool in ("fb_page_post", "THREADS_CREATE_POST"):
            sent = {"message": POST, "page": "Gốm Nhà Mây", "link": "x"}
            for back in ({"message": POST}, dict(sent, page_id="1", title="T", creation_id="7", trace=1)):
                for result, blocked in ((OK, True), (FAIL, False)):
                    self.assertIsNone(self.rig.pre(tool, sent, {"n": 1}))
                    self.rig.post(tool, back, result, {"n": 1, "more": 2})
                    self.rig.now += DAY if blocked else 0
                    self.assertEqual(bool(self.rig.run(tool, sent, FAIL)), blocked, (tool, back))
                    self.rig.now += 1

    def test_damaged_file_starts_empty_keeps_the_bad_copy_and_logs(self):
        path = os.path.join(self.dir, "da-dang.json")
        for junk in (b"{{{ not json", b"[1, 2]", b"\xff\xfe\x00bad"):
            with open(path, "wb") as handle:
                handle.write(junk)
            with self.assertLogs("chong-dang-trung", "WARNING"):
                self.assertIsNone(self.rig.run("fb_page_post", fb(page=repr(junk))))
            with open(path + ".corrupt", "rb") as handle:
                self.assertEqual(handle.read(), junk)
            self.assertTrue(self.rig.run("fb_page_post", fb(page=repr(junk))))

    def test_unwritable_folder_still_remembers_in_memory(self):
        blocker = os.path.join(self.dir, "a-file")
        open(blocker, "w").close()
        rig = Rig(os.path.join(blocker, "data"))
        with self.assertLogs("chong-dang-trung", "WARNING"):
            self.assertIsNone(rig.run("fb_page_post", fb()))
        self.assertTrue(rig.run("fb_page_post", fb()))
        self.assertFalse(os.path.exists(os.path.join(blocker, "data")))

    def test_expired_entries_are_swept_after_24h_15min(self):
        self.rig.run("fb_page_post", fb())
        for now, kept in ((START + DAY + HOLD, 2), (START + DAY + HOLD + 1, 2)):  # the first leaves on the second pass
            self.rig.now = now
            self.rig.run("fb_page_post", fb(page=str(now)))
            self.assertEqual(len(self.rig.book()["posts"]), kept, now)

    def test_manifest_values_the_customer_sees(self):
        with open(os.path.join(PLUGIN_DIR, "plugin.yaml"), encoding="utf-8") as handle:
            meta = dict(line.rstrip("\n").split(": ", 1) for line in handle if line.strip())
        want = {"slug": "chong-dang-trung", "min_mode": "readonly", "enabled": "true", "tools": "[]",
                "hooks": "[pre_tool_call, post_tool_call]", "name": "Chống đăng trùng",
                "name_en": "Duplicate post guard", "author": "Naota (bundled)"}
        self.assertEqual({k: meta[k] for k in want}, want)
        self.assertGreater(tuple(map(int, meta["version"].split("."))), (1, 0, 0))
        self.assertTrue("24 giờ" in meta["description"] and "24 hours" in meta["description_en"])
        self.assertNotIn("\u2014", "".join(meta.values()))


if __name__ == "__main__":
    unittest.main(verbosity=1)
