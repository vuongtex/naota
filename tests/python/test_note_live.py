"""WS /ws/graph: live note changes, called through the WebSocket surface."""
import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import os
import queue
import sys
import threading
import time
import types
import unittest

from starlette.websockets import WebSocketDisconnect

import note_live
from _note_map_kit import NFC_NAME, NFD_NAME, StoreCase, receive, write

ADDED, MODIFIED, DELETED = 1, 2, 3


def feed_threads():
    return sum(1 for thread in threading.enumerate() if thread.name == "note-feed")


def wait_until(check, timeout=5.0):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        if check():
            return True
        time.sleep(0.02)
    return check()


class FakeWatcher:
    """Stands in for the optional library: the test decides which events arrive."""

    def __init__(self, fail=False):
        self.events = queue.Queue()
        self.opened = self.closed = 0
        self.fail = fail
        module = types.ModuleType("watchfiles")
        module.watch = self.watch
        sys.modules["watchfiles"] = module

    def watch(self, folder, **options):
        if self.fail:
            raise OSError("no watch handles left")
        self.folder, self.options = folder, options
        self.opened += 1
        quiet_since = time.monotonic()
        try:
            while not options["stop_event"].is_set():
                try:
                    batch = self.events.get(timeout=0.02)
                except queue.Empty:
                    # Like the library: an empty batch after rust_timeout ms of silence.
                    if (time.monotonic() - quiet_since) * 1000 < options["rust_timeout"]:
                        continue
                    batch = set()
                quiet_since = time.monotonic()
                if batch or options["yield_on_timeout"]:
                    yield batch
        finally:
            self.closed += 1


class Polling(StoreCase):
    """The library is missing: changes arrive through the fallback sweep (H19)."""

    def setUp(self):
        super().setUp()
        sys.modules["watchfiles"] = None  # importing it fails, as on a bare machine

    def test_h17_h19_new_then_edited_note_example_5(self):
        self.garden()
        client = self.serve()
        with client.websocket_connect("/ws/graph?source=brain") as one, \
                client.websocket_connect("/ws/graph") as two:
            write(self.brain, "04 - Kỹ thuật/Phân trùn.md",
                  "[[Trang chủ]] [[TRANG CHỦ|lần nữa]] [[Chưa có]]\n```\n[[ $a == b ]]\n```\n`[[mã]]`")
            first = receive(one)
            self.assertEqual(first["type"], "graph_add")
            self.assertTrue(first["isNew"])
            self.assertEqual(first["linkTargets"], ["trang chủ", "chưa có"])  # once each, no code
            node = first["node"]
            self.assertEqual((node["id"], node["label"], node["folder"]),
                             ("phân trùn", "Phân trùn", "04 - Kỹ thuật"))
            self.assertEqual(receive(two), first)  # H21: every tab gets the same change
            # H17: same id and path as the map gives for this note.
            on_map = next(n for n in client.get("/graph?orphans=1").json()["nodes"] if n["id"] == "phân trùn")
            self.assertEqual({k: node[k] for k in ("id", "label", "folder", "path", "color", "t")},
                             {k: on_map[k] for k in ("id", "label", "folder", "path", "color", "t")})
            self.assertNotIn(os.path.basename(self.tmp), str(first))
            write(self.brain, "04 - Kỹ thuật/Phân trùn.md", "thêm một dòng [[Đất phèn]]")
            second = receive(one)
            self.assertFalse(second["isNew"])
            self.assertEqual(second["linkTargets"], ["đất phèn"])
            self.assertFalse(receive(two)["isNew"])

    def test_h17_h18_h22_hidden_other_files_deletes_and_quiet_time_send_nothing(self):
        self.garden()
        client = self.serve()
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            write(self.brain, ".trash/Rác.md", "[[Trang chủ]]")
            write(self.brain, ".an.md", "x")
            write(self.brain, "anh.txt", "[[Trang chủ]]")
            os.remove(os.path.join(self.brain, "kich-ban.md"))  # H22
            time.sleep(1.0)  # several sweeps with nothing to say (H18)
            write(self.brain, "Thật.md")
            self.assertEqual(receive(socket)["node"]["id"], "thật")  # nothing came before it
        self.assertNotIn("kich-ban", [n["id"] for n in client.get("/graph?orphans=1").json()["nodes"]])

    def test_h18_quiet_sweeps_read_no_file(self):
        import note_live
        self.garden()
        reads = []
        real = note_live.read_targets
        note_live.read_targets = lambda path: (reads.append(path), real(path))[1]
        self.addCleanup(setattr, note_live, "read_targets", real)
        with self.serve().websocket_connect("/ws/graph?source=brain"):
            time.sleep(1.0)
        self.assertEqual(reads, [])

    def test_h24_h25_names_in_live_updates(self):
        write(self.brain, "GHI CHU.MD", "[[trang chủ]]")
        write(self.brain, "Trang chủ.md")
        client = self.serve()
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            # File name with split accents, link typed with split accents too.
            write(self.brain, NFD_NAME + ".md", f"[[{NFD_NAME}|x]] [[Nhật ký]]")
            got = receive(socket)
            self.assertEqual((got["node"]["id"], got["node"]["label"]), (NFC_NAME.lower(), NFC_NAME))
            self.assertEqual(got["linkTargets"], ["nhật ký"])  # its own name is left out (H5)
            self.assertTrue(got["node"]["path"].endswith(NFD_NAME + ".md"))
            # The reverse: joined file name, text typed either way.
            write(self.brain, "kho/" + NFC_NAME + " hai.md", f"[[{NFC_NAME}]] [[{NFD_NAME.upper()}]]")
            got = receive(socket)
            self.assertEqual(got["node"]["id"], NFC_NAME.lower() + " hai")
            self.assertEqual(got["linkTargets"], [NFC_NAME.lower()])
            # H25: an upper-case suffix is a note on this path too (example 11).
            write(self.brain, "GHI CHU.MD", "[[trang chủ]] sửa")
            got = receive(socket)
            self.assertEqual((got["node"]["id"], got["isNew"]), ("ghi chu", False))
            self.assertEqual(got["node"]["path"], "Vườn/GHI CHU.MD")
            on_map = {n["id"] for n in client.get("/graph?orphans=1").json()["nodes"]}
            self.assertLessEqual({NFC_NAME.lower(), NFC_NAME.lower() + " hai", "ghi chu"}, on_map)

    def test_h5_live_update_leaves_out_the_note_itself(self):
        write(self.brain, "Co.md")
        client = self.serve()
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            # Split-accent file name, joined text: still the same note.
            write(self.brain, NFD_NAME + ".md", f"[[{NFC_NAME.lower()}]] [[co]] [[chưa có]]")
            got = receive(socket)
            self.assertEqual(got["node"]["id"], NFC_NAME.lower())
            self.assertEqual(got["linkTargets"], ["co", "chưa có"])
            body = client.get("/graph?orphans=1").json()  # the reload draws the same picture
            self.assertEqual(body["edges"], [{"source": NFC_NAME.lower(), "target": "co"}])

    def test_birth_date_survives_a_later_edit(self):
        client = self.serve()
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            made = time.time()
            path = write(self.brain, "Ra đời.md")
            self.assertLess(abs(receive(socket)["node"]["t"] - made), 5)
            later = made + 30 * 86400
            os.utime(path, (later, later))
            info = os.stat(path)
            has_birth = os.name == "nt" or hasattr(info, "st_birthtime")
            want = made if has_birth else later  # no creation date (Linux): the edit date
            live = receive(socket)["node"]["t"]
            on_map = client.get("/graph?orphans=1").json()["nodes"][0]["t"]
            self.assertLess(abs(live - want), 5)
            self.assertEqual(on_map, live)
            # The path Python 3.10 and 3.11 take on Windows: no st_birthtime field at all.
            old = types.SimpleNamespace(st_mtime=info.st_mtime, st_ctime=made)
            self.assertEqual(note_live.birth_seconds(old, windows=True), int(made))
            self.assertEqual(note_live.birth_seconds(old, windows=False), int(later))
            old.st_ctime = later + 9  # never later than the edit date
            self.assertEqual(note_live.birth_seconds(old, windows=True), int(later))

    def test_n2_h19_sweep_sends_a_note_born_beyond_the_limit(self):
        for i in range(4):
            write(self.brain, f"n{i}.md")
        client = self.serve(max_notes=3)
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            write(self.brain, "z-ngoai-muc.md", "[[n0]]")
            got = receive(socket)
            self.assertEqual((got["node"]["id"], got["isNew"]), ("z-ngoai-muc", True))
        self.assertTrue(client.get("/graph/counts").json()["capped"])

    def test_h21_reloading_does_not_pile_up_watchers(self):
        self.garden()
        client = self.serve(linger_seconds=0.6)
        for _ in range(10):  # example 7: ten reloads
            with client.websocket_connect("/ws/graph?source=brain"):
                self.assertEqual(self.service.hub.watcher_count, 1)
                self.assertEqual(feed_threads(), 1)
        self.assertEqual(self.service.hub.watcher_count, 1)  # kept briefly for the next reload
        self.assertTrue(wait_until(lambda: self.service.hub.watcher_count == 0 and feed_threads() == 0))

    def test_nested_folders_report_a_change_once_with_the_map_path(self):
        self.brain = os.path.join(self.vault, "Vườn")
        write(self.vault, "Cũ.md")
        write(self.brain, "Trang chủ.md")
        client = self.serve()
        with client.websocket_connect("/ws/graph?source=all") as socket:
            self.assertEqual(self.service.hub.watcher_count, 1)  # only the outer folder is watched
            write(self.brain, "Trong.md")
            self.assertEqual(receive(socket)["node"]["path"], "Vườn/Trong.md")
            write(self.vault, "Ngoài.md")
            self.assertEqual(receive(socket)["node"]["path"], "vault/Ngoài.md")  # no second "Trong"
            paths = {n["id"]: n["path"] for n in client.get("/graph?orphans=1").json()["nodes"]}
            self.assertEqual((paths["trong"], paths["ngoài"]), ("Vườn/Trong.md", "vault/Ngoài.md"))

    def test_login_is_checked_before_accepting_example_8(self):
        self.garden()
        client = self.serve()
        self.allowed = False
        with self.assertRaises(WebSocketDisconnect) as refused:
            with client.websocket_connect("/ws/graph"):
                pass
        self.assertEqual(refused.exception.code, 1008)
        self.assertEqual(self.service.hub.watcher_count, 0)  # nothing was started for a stranger

    def test_session_cookie_is_what_gets_checked(self):
        self.garden()
        client = self.serve()
        seen = []
        self.service._is_allowed = lambda cookie: seen.append(cookie) or cookie == "good"
        with client.websocket_connect("/ws/graph", headers={"cookie": "naota_session=good; x=1"}):
            pass
        with self.assertRaises(WebSocketDisconnect):
            with client.websocket_connect("/ws/graph", headers={"cookie": "other=good"}):
                pass
        self.assertEqual(seen, ["good", None])

    def test_async_login_check_and_failing_check(self):
        self.garden()
        client = self.serve()

        async def slow_yes(cookie):
            return True

        self.service._is_allowed = slow_yes
        with client.websocket_connect("/ws/graph"):
            pass
        self.service._is_allowed = lambda cookie: 1 / 0
        with self.assertRaises(WebSocketDisconnect):
            with client.websocket_connect("/ws/graph"):
                pass


class WithWatcher(StoreCase):
    """The library is present (a stand-in): events take the fast path."""

    def test_h17_events_are_sent_and_the_watcher_is_released(self):
        self.garden()
        fake = FakeWatcher()
        client = self.serve(poll_seconds=30)  # the sweep cannot be what delivers here
        with client.websocket_connect("/ws/graph?source=brain") as socket, \
                client.websocket_connect("/ws/graph?source=brain") as second:
            self.assertEqual(fake.opened, 1)  # H21: two tabs, one watcher
            self.assertIsNone(fake.options["watch_filter"])
            path = write(self.brain, "Mới.md", "[[Trang chủ]]")
            hidden = write(self.brain, ".git/x.md")
            other = write(self.brain, "a.txt")
            gone = os.path.join(self.brain, "kich-ban.md")
            os.remove(gone)
            fake.events.put({(ADDED, hidden), (ADDED, other), (DELETED, gone), (ADDED, path), (MODIFIED, path)})
            got = receive(socket)
            self.assertEqual((got["node"]["id"], got["isNew"], got["linkTargets"]), ("mới", True, ["trang chủ"]))
            self.assertEqual(receive(second), got)
            fake.events.put({(MODIFIED, path)})  # an echo without a real change stays silent
            draft = write(self.brain, "moi.tmp", "[[Trang chủ]] và [[Đất phèn]]")
            os.replace(draft, path)  # whole at once: the echo above may be read at this moment
            fake.events.put({(ADDED, path)})  # editors save by renaming a temp file over the note
            got = receive(socket)
            self.assertEqual((got["isNew"], got["linkTargets"]), (False, ["trang chủ", "đất phèn"]))
        self.assertTrue(wait_until(lambda: fake.closed == 1 and feed_threads() == 0))
        self.assertTrue(fake.options["stop_event"].is_set())

    def test_h20_mass_change_sends_only_a_part_and_never_replays_the_rest(self):
        self.garden()
        fake = FakeWatcher()
        client = self.serve(poll_seconds=0.3, burst_limit=3)
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            batch = {(ADDED, write(self.brain, f"dong-bo/n{i:02}.md", "[[Trang chủ]]")) for i in range(10)}
            fake.events.put(batch)
            got = [receive(socket)["node"]["id"] for _ in range(3)]
            self.assertEqual(got, ["n00", "n01", "n02"])
            time.sleep(1.0)  # sweeps run meanwhile and must not bring the other seven
            write(self.brain, "Sau.md")
            self.assertEqual(receive(socket)["node"]["id"], "sau")
        self.assertEqual(len(client.get("/graph?orphans=1").json()["nodes"]), 15)  # reload shows all

    def test_n2_note_born_beyond_the_limit_is_still_sent(self):
        for i in range(4):
            write(self.brain, f"n{i}.md")
        fake = FakeWatcher()
        client = self.serve(max_notes=3, poll_seconds=30)
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            fake.events.put({(ADDED, write(self.brain, "z-ngoai-muc.md", "[[n0]]"))})
            got = receive(socket)
            self.assertEqual((got["node"]["id"], got["isNew"]), ("z-ngoai-muc", True))

    def count_sweeps(self):
        sweeps = []
        real = note_live.walk_notes
        note_live.walk_notes = lambda *args: (sweeps.append(1), real(*args))[1]
        self.addCleanup(setattr, note_live, "walk_notes", real)
        return sweeps

    def test_h18_sweeps_are_sparse_while_events_work(self):
        self.garden()
        fake = FakeWatcher()
        sweeps = self.count_sweeps()
        client = self.serve(poll_seconds=0.1, quiet_seconds=30)
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            fake.events.put({(ADDED, write(self.brain, "Mới.md"))})
            self.assertEqual(receive(socket)["node"]["id"], "mới")
            time.sleep(1.0)  # ten fast beats long
            self.assertEqual(len(sweeps), 1)  # only the baseline taken when the tab connected

    def test_h19_missed_change_brings_the_fast_rhythm_until_events_return(self):
        self.garden()
        fake = FakeWatcher()
        sweeps = self.count_sweeps()
        client = self.serve(poll_seconds=0.1, quiet_seconds=1.0)
        with client.websocket_connect("/ws/graph?source=brain") as socket:
            write(self.brain, "Ổ mạng.md")  # no event: only a sweep can find it
            self.assertEqual(receive(socket)["node"]["id"], "ổ mạng")
            before = len(sweeps)
            time.sleep(0.8)
            self.assertGreaterEqual(len(sweeps) - before, 4)  # fast beats now
            fake.events.put({(ADDED, write(self.brain, "Có tin.md"))})
            self.assertEqual(receive(socket)["node"]["id"], "có tin")
            time.sleep(0.15)  # lets a beat that was already running finish
            before = len(sweeps)
            time.sleep(0.6)
            self.assertLessEqual(len(sweeps) - before, 1)  # sparse again

    def test_h19_watcher_that_cannot_start_falls_back_to_sweeping(self):
        self.garden()
        FakeWatcher(fail=True)
        with self.serve().websocket_connect("/ws/graph?source=brain") as socket:
            write(self.brain, "Vẫn tới.md")
            self.assertEqual(receive(socket)["node"]["id"], "vẫn tới")

    def test_h19_events_that_never_come_are_covered_by_the_sweep(self):
        self.garden()
        FakeWatcher()  # behaves like a network drive: watching works, no event is reported
        with self.serve().websocket_connect("/ws/graph?source=brain") as socket:
            write(self.brain, "Ổ mạng.md")
            got = receive(socket)
            self.assertEqual((got["node"]["id"], got["isNew"]), ("ổ mạng", True))


if __name__ == "__main__":
    unittest.main()
