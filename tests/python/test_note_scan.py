"""GET /graph and GET /graph/counts, called through the HTTP surface."""
import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import asyncio
import os
import re
import time
import unittest

import httpx

import note_scan
from _note_map_kit import NFC_NAME, NFD_NAME, StoreCase, link_folder, write


def ids(body):
    return sorted(node["id"] for node in body["nodes"])


class MapData(StoreCase):
    def test_h1_h5_example_garden_with_lone_dots(self):
        self.garden()
        write(self.brain, "anh.txt", "[[Trang chủ]]")
        write(self.brain, ".an.md", "[[Trang chủ]]")
        write(self.brain, ".obsidian/plugins/x/Ghi.md", "[[Trang chủ]]")
        body = self.serve().get("/graph?orphans=1").json()
        self.assertEqual(ids(body), ["kich-ban", "trang chủ", "tưới nhỏ giọt", "đất phèn"])
        # H5: mutual links are one line, a self link and a missing target are none.
        self.assertEqual(body["edges"], [{"source": "trang chủ", "target": "tưới nhỏ giọt"}])
        self.assertEqual(body["stats"], {"total_notes": 4, "total_links": 1, "orphans": 2, "hidden": 0, "all_notes": 4,
                                         "all_links": 1, "left_out": 0, "scan_capped": False})
        self.assertEqual(set(body), {"nodes", "edges", "categories", "stats"})

    def test_h1_follows_folder_shortcuts_without_looping(self):
        self.garden()
        outside = os.path.join(self.tmp, "ngoai")
        write(outside, "Khách.md", "[[Trang chủ]]")
        if not (link_folder(outside, os.path.join(self.brain, "tat")) and
                link_folder(self.brain, os.path.join(self.brain, "04 - Kỹ thuật", "vong"))):
            self.skipTest("this machine cannot create folder shortcuts")
        body = self.serve().get("/graph?orphans=1").json()
        self.assertEqual(len(body["nodes"]), 5)
        self.assertEqual([n["path"] for n in body["nodes"] if n["id"] == "khách"], ["Vườn/tat/Khách.md"])

    def test_h2_same_name_is_one_dot_first_file_kept_links_pooled(self):
        write(self.brain, "a/Sổ tay.md", "[[Một]]")
        write(self.brain, "b/SỔ TAY.md", "[[Hai]]")
        write(self.brain, "Một.md")
        write(self.brain, "Hai.md")
        body = self.serve().get("/graph?orphans=1").json()
        self.assertEqual(ids(body), ["hai", "một", "sổ tay"])
        node = next(n for n in body["nodes"] if n["id"] == "sổ tay")
        self.assertEqual((node["path"], node["links"]), ("Vườn/a/Sổ tay.md", 2))
        self.assertEqual(self.serve().get("/graph/counts").json(), {"nodes": 3, "links": 2, "capped": False})

    def test_h4_code_makes_no_dot_and_no_line_but_real_links_stay(self):
        write(self.brain, "kich.md", "```\n[[ $so -gt 3 ]] [[Đích]]\n```\n`[[Đích]]`\n[[Thật]]\n")
        write(self.brain, "Đích.md")
        write(self.brain, "Thật.md")
        body = self.serve().get("/graph?orphans=1").json()
        self.assertEqual(body["edges"], [{"source": "kich", "target": "thật"}])
        self.assertEqual(len(body["nodes"]), 3)

    def test_h6_h11_node_fields_and_no_server_path(self):
        self.garden()
        before = int(time.time())
        reply = self.serve().get("/graph?orphans=1")
        by_id = {n["id"]: n for n in reply.json()["nodes"]}
        node = by_id["tưới nhỏ giọt"]
        self.assertEqual(node["label"], "Tưới nhỏ giọt")
        self.assertEqual(node["path"], "Vườn/04 - Kỹ thuật/Tưới nhỏ giọt.md")
        self.assertEqual(node["folder"], "04 - Kỹ thuật")
        self.assertEqual(node["links"], 2)  # linked both ways: both links count, as in 1.177.0
        self.assertTrue(re.fullmatch(r"#[0-9a-f]{6}", node["color"]))
        self.assertIsInstance(node["t"], int)
        self.assertTrue(before - 60 <= node["t"] <= before + 60)
        self.assertEqual(by_id["trang chủ"]["folder"], "root")
        self.assertEqual(by_id["đất phèn"]["links"], 0)
        self.assertNotIn(os.path.basename(self.tmp), reply.text)  # H11

    def test_h7_h28_hiding_lone_dots(self):
        self.garden()
        client = self.serve()
        body = client.get("/graph?orphans=0").json()
        self.assertEqual(ids(body), ["trang chủ", "tưới nhỏ giọt"])
        self.assertEqual(body["stats"], {"total_notes": 2, "total_links": 1, "orphans": 2, "hidden": 2, "all_notes": 2,
                                         "all_links": 1, "left_out": 0, "scan_capped": False})
        # H28: labels count only the dots sent; "Đất phèn" is hidden here.
        self.assertEqual(body["categories"], [{"name": "Kỹ thuật", "count": 1}, {"name": "Vườn", "count": 1}])
        self.assertEqual(client.get("/graph").json(), body)  # default hides lone dots
        shown = client.get("/graph?orphans=1").json()["categories"]
        self.assertEqual(shown, [{"name": "Kỹ thuật", "count": 2}, {"name": "Vườn", "count": 2}])

    def test_h7_store_without_lines_returns_every_dot(self):
        write(self.brain, "A.md")
        write(self.brain, "B.md", "[[Không có]]")
        body = self.serve().get("/graph?orphans=0").json()
        self.assertEqual(ids(body), ["a", "b"])
        self.assertEqual(body["stats"], {"total_notes": 2, "total_links": 0, "orphans": 2, "hidden": 0, "all_notes": 2,
                                         "all_links": 0, "left_out": 0, "scan_capped": False})

    def test_h8_h29_folder_labels_example_13(self):
        for i in range(3):
            write(self.brain, f"2024 Hoá đơn/hd{i}.md")
        write(self.brain, "03_Khách hàng/a.md")
        write(self.brain, "03_Khách hàng/sâu/hơn/b.md")  # counts for its direct folder "hơn"
        write(self.brain, "03_Khách hàng/c.md")
        write(self.brain, "2. Nháp/n.md")
        cats = self.serve().get("/graph?orphans=1").json()["categories"]
        self.assertEqual(cats, [{"name": "2024 Hoá đơn", "count": 3}, {"name": "Khách hàng", "count": 2},
                                {"name": "hơn", "count": 1}, {"name": "Nháp", "count": 1}])

    def test_h8_at_most_eight_labels_ties_in_stable_order(self):
        for i in range(9):
            write(self.brain, f"thu-muc-{i}/n{i}.md")
        write(self.brain, "thu-muc-8/them.md")
        cats = self.serve().get("/graph?orphans=1").json()["categories"]
        self.assertEqual([c["name"] for c in cats], ["thu-muc-8"] + [f"thu-muc-{i}" for i in range(7)])

    def test_h9_over_the_limit_is_cut_not_an_error_shared_across_folders(self):
        for i in range(5):
            write(self.brain, f"b{i}.md", "[[b0]]")
            write(self.vault, f"v{i}.md", "[[b0]]")
        client = self.serve(max_notes=6)
        reply = client.get("/graph?orphans=1")
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(ids(reply.json()), ["b0", "b1", "b2", "b3", "b4", "v0"])
        self.assertEqual(len(client.get("/graph?orphans=1&source=brain").json()["nodes"]), 5)

    def test_h10_same_store_same_answer_even_after_restart(self):
        self.garden()
        first = self.serve().get("/graph?orphans=1").content
        self.assertEqual(self.serve().get("/graph?orphans=1").content, first)
        self.state = os.path.join(self.tmp, "state-2")  # no cache at all
        self.assertEqual(self.serve().get("/graph?orphans=1").content, first)

    def test_h24_split_file_joined_link_and_the_reverse(self):
        for file_name, typed in ((NFD_NAME, NFC_NAME.lower()), (NFC_NAME, NFD_NAME.lower())):
            for name in os.listdir(self.brain):
                os.remove(os.path.join(self.brain, name))
            write(self.brain, file_name + ".md")
            write(self.brain, "Nhật ký.md", f"[[{typed}]]")
            client = self.serve()
            body = client.get("/graph?orphans=1").json()
            self.assertEqual(body["edges"], [{"source": "nhật ký", "target": NFC_NAME.lower()}])
            node = next(n for n in body["nodes"] if n["id"] == NFC_NAME.lower())
            self.assertEqual(node["label"], NFC_NAME)
            self.assertTrue(node["path"].endswith(file_name + ".md"))  # real file name kept
            self.assertEqual(client.get("/graph/counts").json(), {"nodes": 2, "links": 1, "capped": False})

    def test_h24_h2_split_and_joined_files_are_one_dot(self):
        write(self.brain, "a/" + NFC_NAME + ".md")
        write(self.brain, "b/" + NFD_NAME + ".md")
        client = self.serve()
        self.assertEqual(ids(client.get("/graph?orphans=1").json()), [NFC_NAME.lower()])
        self.assertEqual(client.get("/graph/counts").json()["nodes"], 1)

    def test_h25_any_case_of_the_suffix_is_a_note(self):
        write(self.brain, "Trang chủ.Md")
        write(self.brain, "GHI CHU.MD", "[[trang chủ]]")
        client = self.serve()
        body = client.get("/graph?orphans=1").json()
        self.assertEqual(ids(body), ["ghi chu", "trang chủ"])
        self.assertEqual(body["edges"], [{"source": "ghi chu", "target": "trang chủ"}])
        node = next(n for n in body["nodes"] if n["id"] == "ghi chu")
        self.assertEqual((node["label"], node["path"]), ("GHI CHU", "Vườn/GHI CHU.MD"))
        self.assertEqual(client.get("/graph/counts").json(), {"nodes": 2, "links": 1, "capped": False})

    def test_sources_and_path(self):
        write(self.brain, "B.md")
        write(self.vault, "V.md")
        other = os.path.join(self.tmp, "Quán")
        write(other, "Q.md")
        client = self.serve()
        get = lambda query: ids(client.get("/graph?orphans=1&" + query).json())
        self.assertEqual(get(""), ["b", "v"])
        self.assertEqual(get("source=all"), ["b", "v"])
        self.assertEqual(get("source=brain"), ["b"])
        self.assertEqual(get("source=vault"), ["v"])
        self.assertEqual(get("source=vault&path=" + other), ["q"])  # path wins
        self.assertEqual(client.get("/graph/counts").json()["nodes"], 1)  # default: brain
        self.assertEqual(client.get("/graph/counts?source=all").json()["nodes"], 2)
        self.assertEqual(client.get("/graph/counts", params={"path": other}).json()["nodes"], 1)


class Speed(StoreCase):
    def counted_reads(self):
        reads = []
        real = note_scan.read_targets
        note_scan.read_targets = lambda path: (reads.append(path), real(path))[1]
        self.addCleanup(setattr, note_scan, "read_targets", real)
        return reads

    def test_h12_only_new_or_changed_files_are_read_even_after_restart(self):
        self.garden()
        reads = self.counted_reads()
        client = self.serve()
        client.get("/graph")
        self.assertEqual(len(reads), 4)
        client.get("/graph?orphans=1")
        client.get("/graph/counts")
        self.assertEqual(len(reads), 4)
        write(self.brain, "04 - Kỹ thuật/Đất phèn.md", "nay trỏ [[Trang chủ]]")
        write(self.brain, "Mới.md")
        self.assertEqual(len(client.get("/graph?orphans=1").json()["edges"]), 2)
        self.assertEqual(len(reads), 6)
        self.serve().get("/graph")  # a restarted server with the same state folder
        self.assertEqual(len(reads), 6)

    def test_cache_broken_or_unwritable_still_answers(self):
        self.garden()
        expected = self.serve().get("/graph?orphans=1").content
        folder = os.path.join(self.state, "graph-cache")
        for name in os.listdir(folder):
            write(folder, name, '{"v": 99, "files": [1, 2')
        self.assertEqual(self.serve().get("/graph?orphans=1").content, expected)
        for name in os.listdir(folder):
            write(folder, name, '{"v": 1, "root": 5, "files": {"x.md": "odd"}}')
        self.assertEqual(self.serve().get("/graph?orphans=1").content, expected)
        self.state = write(self.tmp, "a-file-not-a-folder", "x")
        self.assertEqual(self.serve().get("/graph?orphans=1").content, expected)

    def test_h13_etag_and_not_modified(self):
        self.garden()
        client = self.serve()
        first = client.get("/graph?orphans=1")
        tag = first.headers["etag"]
        self.assertEqual(first.headers["cache-control"], "no-cache")
        again = client.get("/graph?orphans=1", headers={"If-None-Match": tag})
        self.assertEqual((again.status_code, again.content, again.headers["etag"]), (304, b"", tag))
        listed = client.get("/graph?orphans=1", headers={"If-None-Match": f'"x", {tag[2:]}'})
        self.assertEqual(listed.status_code, 304)
        # The mark of one view must not answer for the other view.
        self.assertEqual(client.get("/graph?orphans=0", headers={"If-None-Match": tag}).status_code, 200)
        steps = [
            lambda: write(self.brain, "04 - Kỹ thuật/Đất phèn.md", "không trỏ ai cả"),      # edit
            lambda: write(self.brain, "Thêm.md"),                                           # add
            lambda: os.rename(os.path.join(self.brain, "Thêm.md"), os.path.join(self.brain, "Đổi.md")),
            lambda: os.remove(os.path.join(self.brain, "Đổi.md")),                          # delete
        ]
        for step in steps:
            step()
            fresh = client.get("/graph?orphans=1", headers={"If-None-Match": tag})
            self.assertEqual(fresh.status_code, 200)
            self.assertNotEqual(fresh.headers["etag"], tag)
            tag = fresh.headers["etag"]

    def test_h14_event_loop_stays_free_during_a_slow_scan(self):
        self.garden()
        self.serve()
        real = os.scandir

        def slow(path):
            time.sleep(0.15)
            return real(path)

        async def run():
            ticks = 0

            async def other_pages():
                nonlocal ticks
                while True:
                    await asyncio.sleep(0.01)
                    ticks += 1

            transport = httpx.ASGITransport(app=self.service_app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                busy = asyncio.create_task(other_pages())
                reply = await client.get("/graph?orphans=1")
                busy.cancel()
            return reply, ticks

        os.scandir = slow
        try:
            reply, ticks = asyncio.run(run())
        finally:
            os.scandir = real
        self.assertEqual(len(reply.json()["nodes"]), 4)
        self.assertGreaterEqual(ticks, 5)


class Counts(StoreCase):
    def quan(self, notes):
        self.brain = os.path.join(self.tmp, "Quán")
        for i in range(notes):
            write(self.brain, f"{'bếp' if i % 2 else 'quầy'}/mon{i}.md", "[[mon0]]")

    def test_h15_counts_match_the_map_with_lone_dots(self):
        self.garden()
        client = self.serve()
        stats = client.get("/graph?orphans=1").json()["stats"]
        counts = client.get("/graph/counts").json()
        self.assertEqual(counts, {"nodes": stats["total_notes"], "links": stats["total_links"], "capped": False})
        self.assertEqual(counts, {"nodes": 4, "links": 1, "capped": False})

    def test_h23_below_the_limit(self):
        self.quan(5)
        self.assertEqual(self.serve(max_notes=6).get("/graph/counts").json(),
                         {"nodes": 5, "links": 4, "capped": False})

    def test_h23_exactly_at_the_limit_then_one_over(self):
        self.quan(6)
        client = self.serve(max_notes=6)
        self.assertEqual(client.get("/graph/counts").json(), {"nodes": 6, "links": 5, "capped": False})
        self.assertEqual(len(client.get("/graph?orphans=1").json()["nodes"]), 6)
        write(self.brain, "Thực đơn tết.md")
        over = client.get("/graph/counts").json()
        self.assertEqual((over["nodes"], over["capped"]), (6, True))
        self.assertEqual(len(client.get("/graph?orphans=1").json()["nodes"]), 6)  # H9

    def test_h23_several_folders_are_judged_together(self):
        self.quan(6)
        write(self.vault, "kho/Cũ một.md")
        write(self.vault, "Cũ hai.md")
        client = self.serve(max_notes=6)
        self.assertEqual(client.get("/graph/counts?source=all").json(), {"nodes": 6, "links": 5, "capped": True})
        self.assertFalse(client.get("/graph/counts?source=brain").json()["capped"])
        self.assertEqual(client.get("/graph/counts?source=vault").json(), {"nodes": 2, "links": 0, "capped": False})

    def test_h23_all_fits_and_same_named_extra_file_is_already_counted(self):
        self.quan(4)
        write(self.vault, "Cũ một.md")
        write(self.vault, "MON0.md")  # same dot as the brain's mon0
        client = self.serve(max_notes=5)
        self.assertEqual(client.get("/graph/counts?source=all").json(), {"nodes": 5, "links": 3, "capped": False})

    def test_h16_counts_may_lag_briefly(self):
        self.garden()
        client = self.serve()
        self.service.graph.counts_ttl = 1.0
        self.assertEqual(client.get("/graph/counts").json()["nodes"], 4)
        write(self.brain, "Mới.md")
        self.assertEqual(client.get("/graph/counts").json()["nodes"], 4)
        time.sleep(1.1)
        self.assertEqual(client.get("/graph/counts").json()["nodes"], 5)


class Failures(StoreCase):
    def test_missing_folder_is_an_empty_map(self):
        self.brain = os.path.join(self.tmp, "không có")
        self.vault = None
        client = self.serve()
        body = client.get("/graph?orphans=1").json()
        self.assertEqual((body["nodes"], body["edges"], body["categories"]), ([], [], []))
        self.assertEqual(body["stats"], {"total_notes": 0, "total_links": 0, "orphans": 0, "hidden": 0, "all_notes": 0,
                                         "all_links": 0, "left_out": 0, "scan_capped": False})
        self.assertEqual(client.get("/graph/counts").json(), {"nodes": 0, "links": 0, "capped": False})
        self.assertEqual(client.get("/graph/counts?path=Z:/nowhere/at/all").json()["nodes"], 0)

    def test_bad_encoding_and_unreadable_file_do_not_break_the_map(self):
        self.garden()
        with open(os.path.join(self.brain, "hong.md"), "wb") as handle:
            handle.write(b"\xff\xfe\x00 [[Trang ch\xe1\xbb\xa7]] \xc3")
        real = note_scan.read_targets
        note_scan.read_targets = lambda path: None if path.endswith("kich-ban.md") else real(path)
        self.addCleanup(setattr, note_scan, "read_targets", real)
        body = self.serve().get("/graph?orphans=1").json()
        self.assertEqual(len(body["nodes"]), 5)
        self.assertIn({"source": "hong", "target": "trang chủ"}, body["edges"])

    def test_path_can_be_refused_by_the_host(self):
        self.garden()
        self.serve()
        self.service._path_allowed = lambda path: False
        client = self.client
        self.assertEqual(client.get("/graph/counts", params={"path": self.brain}).json()["nodes"], 0)


if __name__ == "__main__":
    unittest.main()
