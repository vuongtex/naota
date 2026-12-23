"""Checks for pack_content.py. Run: python test_pack_content.py
Every case names the section of mo-ta.md it covers. Packs and brains are temporary."""
from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
import pack_content
from pack_content import PackContent

PACK = "naota.demo"


def normalise(text):
    text = re.sub(r"\d{4}-\d{2}-\d{2}", "<DATE>", text.replace("\r\n", "\n").replace("\ufeff", ""))
    return "\n".join(line.rstrip() for line in text.split("\n")).strip() + "\n"


def read_front(text):
    match = re.match(r"---\n(.*?)^---", text, re.S | re.M)
    pairs = (line.split(":", 1) for line in match[1].splitlines() if ":" in line) if match else ()
    return {k.strip(): v.strip().strip('"') for k, v in pairs}


def agent(slug, body="Chào khách.", extra=""):
    return f"---\nslug: {slug}\nname: Tên {slug}\n{extra}---\n{body}\n"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def link_dir(link, target):
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        os.symlink(target, link)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="goi-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.data, self.pack = self.tmp / "data", self.tmp / "pack"
        self.brain, self.other = self.tmp / "Shop", self.tmp / "Cá nhân"
        for folder in (self.data, self.brain, self.other):
            folder.mkdir()
        self.put(self.pack / "manifest.json", "{}")
        self.ship("v1")
        self.api = self.make()

    def make(self, **extra):
        opts = dict(normalise=normalise, read_front=read_front, say=lambda vi, en: vi,
                    skill_name_ok=lambda n: bool(re.fullmatch(r"[a-z0-9-]+", n)))
        return PackContent(self.data, **{**opts, **extra})

    @staticmethod
    def put(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    @staticmethod
    def get(path):
        return path.read_bytes().decode("utf-8")

    def ship(self, version, pack=None):
        pack = pack or self.pack
        self.put(pack / "agents/ban-hang.md", agent("ban-hang", version))
        self.put(pack / "workflows/chot-don.md", agent("chot-don", version))
        self.put(pack / "skills/tinh-gia/SKILL.md", agent("tinh-gia", version))
        self.put(pack / "skills/tinh-gia/phu/gia.txt", version)

    def install(self, brain=None, api=None, pack_id=PACK, pack=None):
        out = (api or self.api).install(pack_id, pack or self.pack, brain or self.brain)
        self.assertEqual(set(out), {"them", "cap_nhat", "doi_ten", "bo_qua", "loi", "brains_khac"})
        self.assertFalse((self.brain / ".naota-goi-tam").exists())
        return out

    def ledger_file(self, pack_id=PACK):
        return self.data / "packs-state" / f"{pack_id}.json"

    def ledger(self, pack_id=PACK):
        return json.loads(self.get(self.ledger_file(pack_id)))

    def keys(self, rows):
        return [r["khoa"] for r in rows]

    ALL = ["agents/ban-hang", "workflows/chot-don", "skills/tinh-gia"]

    @property
    def agent_file(self):
        return self.brain / "agents/ban-hang.md"

    @property
    def skill(self):
        return self.brain / "skills/tinh-gia"


class Contract(Base):
    def test_4_carried(self):
        self.put(self.pack / "skills/khong-co-file/x.txt", "x")
        self.put(self.pack / "agents/ghi-chu.txt", "x")
        self.assertEqual(self.api.carried(self.pack),
                         {"agents": ["ban-hang"], "workflows": ["chot-don"], "skills": ["tinh-gia"]})
        self.assertEqual(self.api.carried(self.tmp / "khong-co"), {"agents": [], "workflows": [], "skills": []})

    def test_4_ledger_shape_and_flat_copy(self):
        self.install()
        self.install(self.other)
        book = self.ledger()
        self.assertEqual(list(book["brains"]), [str(self.brain), str(self.other)])
        self.assertEqual(book["brain"], str(self.brain))
        self.assertEqual(book["items"], book["brains"][str(self.brain)]["items"])
        self.assertEqual(book["items"]["skills/tinh-gia"].keys(), {"duong", "hash", "loai", "slug"})

    def test_4_hash_formula_file(self):
        self.put(self.pack / "agents/ban-hang.md", "\ufeff---\r\nslug: ban-hang\r\n---\r\nTừ 2026-12-23  \r\n\r\n")
        self.install()
        self.assertEqual(self.ledger()["items"]["agents/ban-hang"]["hash"],
                         sha("---\nslug: ban-hang\n---\nTừ <DATE>\n"))

    def test_4_hash_formula_skill_order(self):
        folder = self.pack / "skills/tinh-gia"
        shutil.rmtree(folder)
        for name in ("SKILL.md", "a/z.txt", "a-b.txt", "Beta.txt", "alpha.txt"):
            self.put(folder / name, name)
        (folder / "anh.bin").write_bytes(b"\xff\xfeA")
        self.install()
        # Segment by segment: the folder "a" sorts before "a-b.txt", unlike whole strings.
        order = (["a/z.txt", "a-b.txt", "alpha.txt", "anh.bin", "Beta.txt", "SKILL.md"] if os.name == "nt"
                 else ["Beta.txt", "SKILL.md", "a/z.txt", "a-b.txt", "alpha.txt", "anh.bin"])
        text = "".join(n + ("\ufffd\ufffdA\n" if n == "anh.bin" else n + "\n") for n in order)
        self.assertEqual(self.ledger()["items"]["skills/tinh-gia"]["hash"], sha(text))
        self.assertEqual((self.skill / "anh.bin").read_bytes(), b"\xff\xfeA")

    def test_4_old_brain_keeps_its_folder(self):
        self.put(self.brain / "Naota/agents/cu.md", agent("cu"))
        self.install()
        self.assertTrue((self.brain / "Naota/agents/ban-hang.md").is_file())
        self.assertFalse((self.brain / "agents").exists())
        self.assertTrue((self.brain / "workflows/chot-don.md").is_file())
        (self.brain / "agents").mkdir()  # the owner moved to the new layout later
        self.ship("v2")
        self.assertIn("agents/ban-hang", self.keys(self.install()["cap_nhat"]))
        self.assertIn("v2", self.get(self.brain / "Naota/agents/ban-hang.md"))
        self.assertIn("agents/ban-hang", self.api.remove(PACK)["da_xoa"])

    def test_4_old_flat_ledger_relative_and_absolute(self):
        for absolute in (False, True):
            with self.subTest(absolute=absolute):
                self.put(self.agent_file, agent("ban-hang", "v0"))
                where = str(self.agent_file) if absolute else "agents/ban-hang.md"
                self.put(self.ledger_file(), json.dumps({"brain": str(self.brain), "items": {"agents/ban-hang": {
                    "duong": where, "hash": sha(agent("ban-hang", "v0")), "loai": "agents", "slug": "ban-hang"}}}))
                self.assertIn("agents/ban-hang", self.keys(self.install()["cap_nhat"]))
                self.assertIn("v1", self.get(self.agent_file))


class Installing(Base):
    def test_5_1a_new(self):
        out = self.install()
        self.assertEqual(self.keys(out["them"]), self.ALL)
        self.assertEqual(out["them"][2], {"khoa": "skills/tinh-gia", "duong": str(self.skill)})
        self.assertEqual(out["loi"], [])
        self.assertEqual(self.get(self.skill / "phu/gia.txt"), "v1")

    def test_5_1b_untouched_is_replaced(self):
        self.install()
        self.ship("v2")
        (self.pack / "skills/tinh-gia/phu/gia.txt").unlink()
        self.assertEqual(self.keys(self.install()["cap_nhat"]), self.ALL)
        self.assertIn("v2", self.get(self.agent_file))
        self.assertFalse((self.skill / "phu/gia.txt").exists())

    def test_5_1b_disabled_skill_stays_disabled(self):  # example 2
        self.install()
        off = self.brain / "skills/.disabled/tinh-gia"
        off.parent.mkdir()
        self.skill.rename(off)
        for version in ("v2", "v3"):
            self.ship(version)
            self.install()
            self.assertIn(version, self.get(off / "SKILL.md"))
            self.assertFalse(self.skill.exists())

    def test_5_1c_edited_is_kept(self):  # example 1
        self.install()
        self.put(self.agent_file, agent("ban-hang", "lời của chủ"))
        self.put(self.skill / "them.txt", "file chủ thêm")
        self.ship("v2")
        out = self.install()
        self.assertEqual(self.keys(out["bo_qua"]), ["agents/ban-hang", "skills/tinh-gia"])
        self.assertTrue(out["bo_qua"][0]["vi_sao"])
        self.assertIn("lời của chủ", self.get(self.agent_file))
        self.assertIn("v1", self.get(self.skill / "SKILL.md"))
        self.assertIn("agents/ban-hang", self.ledger()["items"])
        gone = self.api.remove(PACK)
        self.assertEqual(gone["giu_lai"], ["agents/ban-hang", "skills/tinh-gia"])
        self.assertTrue(self.agent_file.exists())
        again = self.install()
        self.assertEqual([r["slug"] for r in again["doi_ten"]], ["ban-hang-2", "tinh-gia-2"])

    def test_5_1d_deleted_comes_back(self):
        self.put(self.agent_file, agent("ban-hang", "của chủ"))
        self.install()
        two = self.brain / "agents/ban-hang-2.md"
        two.unlink()
        shutil.rmtree(self.skill)
        self.skill.mkdir()  # an emptied folder is a deleted skill
        self.assertEqual(self.keys(self.install()["them"]), ["agents/ban-hang", "skills/tinh-gia"])
        self.assertIn("slug: ban-hang-2", self.get(two))
        self.assertTrue((self.skill / "SKILL.md").is_file())

    def test_5_1d_deleted_and_name_taken_by_another_pack(self):
        self.install()
        self.agent_file.unlink()
        rival = self.tmp / "goi-b"
        self.put(rival / "agents/ban-hang.md", agent("ban-hang", "của gói B"))
        self.install(pack_id="b", pack=rival)
        out = self.install()
        self.assertEqual(self.keys(out["doi_ten"]), ["agents/ban-hang"])
        self.assertIn("của gói B", self.get(self.agent_file))
        self.assertIn("agents/ban-hang", self.api.remove(PACK)["da_xoa"])
        self.assertTrue(self.agent_file.exists())

    def test_5_1e_identical_is_adopted(self):
        self.put(self.agent_file, agent("ban-hang", "v1").replace("\n", "\r\n"))
        shutil.copytree(self.pack / "skills/tinh-gia", self.brain / "skills/.disabled/tinh-gia")
        out = self.install()
        self.assertEqual(self.keys(out["cap_nhat"]), ["agents/ban-hang", "skills/tinh-gia"])
        self.assertIn(b"\r\n", self.agent_file.read_bytes())
        self.assertFalse(self.skill.exists())
        self.assertIn("agents/ban-hang", self.ledger()["items"])

    def test_5_1e_identical_item_of_another_pack_is_not_adopted(self):
        self.install()
        self.assertEqual(self.keys(self.install(pack_id="b")["doi_ten"]), self.ALL)
        self.api.remove("b")
        self.assertTrue(self.agent_file.exists() and self.skill.exists())

    def test_5_1f_different_gets_new_name(self):
        mine = agent("ban-hang", "của chủ")
        self.put(self.agent_file, mine)
        self.put(self.brain / "agents/ban-hang-2.md", "cũng của chủ")
        self.put(self.brain / "skills/.disabled/tinh-gia/SKILL.md", "của chủ, đang tắt")
        out = self.install()
        self.assertEqual(out["doi_ten"][0], {"khoa": "agents/ban-hang", "duong": str(self.brain / "agents" / "ban-hang-3.md"),
                                             "slug": "ban-hang-3", "goc": "ban-hang", "loai": "agents"})
        self.assertEqual(self.get(self.agent_file), mine)
        self.assertEqual(self.get(self.brain / "agents/ban-hang-3.md"), agent("ban-hang-3", "v1").replace(
            "Tên ban-hang-3", "Tên ban-hang"))
        self.assertIn("slug: tinh-gia-2", self.get(self.brain / "skills/tinh-gia-2/SKILL.md"))
        self.ship("v2")
        self.assertEqual(len(self.install()["cap_nhat"]), 3)
        self.assertIn("slug: ban-hang-3", self.get(self.brain / "agents/ban-hang-3.md"))
        self.assertIn("v2", self.get(self.brain / "agents/ban-hang-3.md"))

    def test_5_1f_pack_own_name_with_suffix(self):
        self.put(self.pack / "agents/ban-hang-2.md", agent("ban-hang-2", "mục khác của gói"))
        self.put(self.agent_file, "của chủ")
        self.assertEqual([r["slug"] for r in self.install()["doi_ten"]], ["ban-hang-3"])
        self.assertIn("mục khác", self.get(self.brain / "agents/ban-hang-2.md"))

    def test_5_1g_line_endings_are_not_edits(self):
        self.install()
        self.put(self.agent_file, agent("ban-hang", "v1").replace("\n", "  \r\n"))
        self.ship("v2")
        self.assertIn("agents/ban-hang", self.keys(self.install()["cap_nhat"]))

    def test_5_1h_model_assignment(self):
        seen = []

        def assign(path, keep):
            seen.append(keep)
            text = Path(path).read_text(encoding="utf-8")
            if "model:" not in text:
                Path(path).write_text(text.replace("name:", "model: may-a\nname:", 1), encoding="utf-8")

        api = self.make(assign_model=assign)
        self.install(api=api)
        self.ship("v2")
        self.assertIn("agents/ban-hang", self.keys(self.install(api=api)["cap_nhat"]))
        self.assertEqual(seen, [{}, {"model": "may-a"}])
        self.assertIn("model: may-a", self.get(self.agent_file))
        self.ship("v3")
        self.install()  # nobody assigns this time, the choice still survives
        self.assertIn("model: may-a", self.get(self.agent_file))
        self.assertIn("v3", self.get(self.agent_file))

    def test_5_1h_owner_model_survives(self):
        self.install()
        self.put(self.agent_file, agent("ban-hang", "v1", 'model: "chu/chon:1"\n'))
        self.ship("v2")
        self.install()
        self.assertIn("chu/chon:1", self.get(self.agent_file))

    def test_3_assignment_failure_still_installs(self):
        def broken(path, keep):
            Path(path).write_text("nửa file", encoding="utf-8")
            raise RuntimeError("hết mạng")

        out = self.install(api=self.make(assign_model=broken))
        self.assertIn("agents/ban-hang", self.keys(out["them"]))
        self.assertEqual(self.get(self.agent_file), agent("ban-hang", "v1"))
        self.assertIn("hết mạng", out["loi"][0])
        self.assertIn("agents/ban-hang", self.api.remove(PACK)["da_xoa"])

    def test_5_1i_dropped_item_becomes_the_owners(self):
        self.install()
        (self.pack / "agents/ban-hang.md").unlink()
        self.install()
        self.assertNotIn("agents/ban-hang", self.ledger()["items"])
        self.assertNotIn("agents/ban-hang", self.api.remove(PACK)["da_xoa"])
        self.assertTrue(self.agent_file.exists())

    def test_5_1i_unreadable_pack_disowns_nothing(self):
        self.install()
        before = self.ledger()
        shutil.rmtree(self.pack)
        self.assertTrue(self.install()["loi"])
        self.pack.mkdir()
        self.assertTrue(self.install()["loi"])
        self.assertEqual(self.ledger(), before)

    def test_5_1j_one_broken_item(self):
        self.put(self.brain / "agents", "một file, không phải thư mục")
        out = self.install()
        self.assertEqual(len(out["loi"]), 1)
        self.assertEqual(self.keys(out["them"]), self.ALL[1:])

    def test_5_1j_link_below_a_kind_folder_is_not_written(self):
        outside = self.tmp / "ngoai"
        outside.mkdir()
        (self.brain / "skills").mkdir()
        link_dir(self.brain / "skills/.disabled", outside)
        self.install()
        (self.brain / "skills/tinh-gia").rename(outside / "tinh-gia")  # switched off, through a link
        self.ship("v2")
        self.assertEqual(self.keys(self.install()["bo_qua"]), ["skills/tinh-gia"])
        self.assertEqual(self.get(outside / "tinh-gia/phu/gia.txt"), "v1")


class GivenBack(Base):
    """Section 5.5: what customers already had."""

    def assert_full(self, where, expected):
        self.assertTrue(os.path.isabs(where), where)
        self.assertEqual(where, os.path.normpath(where))  # this system's own spelling
        self.assertEqual(where, str(expected))
        self.assertTrue(os.path.exists(where), where)

    def test_5_5_K1_full_paths_in_both_ledger_places(self):
        self.install()
        self.install(self.other)
        book = self.ledger()
        places = [(self.brain, book["items"])] + [
            (root, book["brains"][str(root)]["items"]) for root in (self.brain, self.other)]
        for root, items in places:
            self.assertEqual(list(items), self.ALL)
            self.assert_full(items["agents/ban-hang"]["duong"], root / "agents" / "ban-hang.md")
            self.assert_full(items["workflows/chot-don"]["duong"], root / "workflows" / "chot-don.md")
            self.assert_full(items["skills/tinh-gia"]["duong"], root / "skills" / "tinh-gia")

    def test_5_5_K1_every_save_rewrites_short_paths(self):
        # Left by the first delivery: relative paths. The edited agent is never placed
        # again, so only the save itself can give it a full path.
        self.install()
        self.put(self.agent_file, "chủ sửa")
        book = self.ledger()
        for part in (book, book["brains"][str(self.brain)]):
            for key, rec in part["items"].items():
                rec["duong"] = Path(rec["duong"]).relative_to(self.brain).as_posix()
        self.put(self.ledger_file(), json.dumps(book))
        self.assertEqual(self.api.status(PACK, self.brain)["con"], 3)  # short paths still read
        self.assertEqual(self.keys(self.install()["bo_qua"]), ["agents/ban-hang"])
        book = self.ledger()
        for items in (book["items"], book["brains"][str(self.brain)]["items"]):
            self.assert_full(items["agents/ban-hang"]["duong"], self.agent_file)
            self.assert_full(items["skills/tinh-gia"]["duong"], self.skill)

    def test_5_5_K1_disabled_skill_path_follows_the_folder(self):
        self.install()
        off = self.brain / "skills" / ".disabled" / "tinh-gia"
        off.parent.mkdir()
        self.skill.rename(off)
        self.ship("v2")
        self.assertEqual(self.install()["cap_nhat"][2]["duong"], str(off))
        self.assert_full(self.ledger()["items"]["skills/tinh-gia"]["duong"], off)

    def test_5_5_K2_linked_skills_folder(self):
        outside, far = self.tmp / "o-khac" / "skills", self.tmp / "rieng"
        outside.mkdir(parents=True)
        self.put(far / "giu.txt", "của chủ")
        link_dir(self.brain / "skills", outside)
        out = self.install()
        self.assertEqual((out["loi"], self.keys(out["them"])), ([], self.ALL))
        self.assertEqual(self.get(outside / "tinh-gia/phu/gia.txt"), "v1")  # at the link's target
        self.assertEqual(self.ledger()["items"]["skills/tinh-gia"]["duong"], str(self.skill))
        self.ship("v2")
        self.assertIn("skills/tinh-gia", self.keys(self.install()["cap_nhat"]))
        self.assertEqual(self.get(outside / "tinh-gia/phu/gia.txt"), "v2")
        self.assertEqual([p.name for p in outside.iterdir()], ["tinh-gia"])  # no scratch folder left
        link_dir(outside / "tinh-gia" / "tro-ra", far)  # a link INSIDE the item
        self.assertEqual(self.api.status(PACK, self.brain)["con"], 3)
        out = self.api.remove(PACK)
        self.assertEqual((set(out["da_xoa"]), out["giu_lai"], out["loi"]), (set(self.ALL), [], []))
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue(pack_content._is_link(self.brain / "skills"))  # the owner's link stays
        self.assertEqual(self.get(far / "giu.txt"), "của chủ")  # not followed while deleting

    def test_5_5_K2_linked_agents_new_and_old_place(self):
        for old in (False, True):
            with self.subTest(old=old):
                brain, outside = self.tmp / f"nao-{old}", self.tmp / f"chung-{old}"
                (brain / "Naota").mkdir(parents=True)
                self.put(outside / "cu.md", agent("cu"))
                home = brain / "Naota" / "agents" if old else brain / "agents"
                link_dir(home, outside)
                self.assertEqual(self.install(brain)["loi"], [])
                self.assertEqual(self.ledger()["brains"][str(brain)]["items"]["agents/ban-hang"]["duong"],
                                 str(home / "ban-hang.md"))
                self.ship("v2" if old else "v1b")
                self.assertIn("agents/ban-hang", self.keys(self.install(brain)["cap_nhat"]))
                self.put(outside / "ban-hang.md", "chủ sửa")  # edited: kept through the link too
                self.assertEqual(self.api.remove(PACK)["giu_lai"], ["agents/ban-hang"])
                self.assertEqual(sorted(p.name for p in outside.iterdir()), ["ban-hang.md", "cu.md"])

    def test_5_5_K2_item_that_is_a_link_is_left_alone(self):
        outside, far = self.tmp / "o-khac", self.tmp / "rieng"
        outside.mkdir()
        link_dir(self.brain / "skills", outside)
        self.install()
        shutil.copytree(outside / "tinh-gia", far)
        shutil.rmtree(outside / "tinh-gia")
        link_dir(outside / "tinh-gia", far)  # same text, but the item itself now points away
        self.ship("v2")
        self.assertEqual(self.keys(self.install()["bo_qua"]), ["skills/tinh-gia"])
        self.assertEqual(self.api.remove(PACK)["giu_lai"], ["skills/tinh-gia"])
        self.assertEqual(self.get(far / "phu/gia.txt"), "v1")

    def test_5_5_K3_extension_in_any_case(self):
        self.put(self.pack / "agents/tu-van.MD", agent("tu-van"))
        self.put(self.pack / "workflows/giao-hang.Md", agent("giao-hang"))
        self.put(self.pack / "skills/sai-ten/skill.MD", agent("sai-ten"))
        self.put(self.pack / "skills/sai-ten/Skill.md", agent("sai-ten"))
        carried = self.api.carried(self.pack)
        self.assertEqual(carried, {"agents": ["ban-hang", "tu-van"], "workflows": ["chot-don", "giao-hang"],
                                   "skills": ["tinh-gia"]})  # SKILL.md must be spelt exactly
        out = self.install()
        self.assertEqual((out["loi"], len(out["them"])), ([], 5))
        self.assertIn("tu-van.md", os.listdir(self.brain / "agents"))  # the name is the part before it
        self.assertIn("giao-hang.md", os.listdir(self.brain / "workflows"))
        self.assertFalse((self.brain / "skills/sai-ten").exists())
        self.put(self.pack / "agents/tu-van.MD", agent("tu-van", "v2"))
        self.assertIn("agents/tu-van", self.keys(self.install()["cap_nhat"]))
        self.assertIn("v2", self.get(self.brain / "agents/tu-van.md"))


class ManyBrains(Base):
    def test_5_2a_separate_books(self):
        self.install()
        self.put(self.agent_file, "chủ sửa ở Shop")
        out = self.install(self.other)
        self.assertEqual(self.keys(out["them"]), self.ALL)
        self.assertEqual(self.get(self.agent_file), "chủ sửa ở Shop")

    def test_5_2b_all_refreshed(self):  # example 3
        self.install(self.other)
        self.install()
        self.ship("v2")
        self.assertEqual(self.install()["brains_khac"], ["Cá nhân"])
        self.assertIn("v2", self.get(self.other / "agents/ban-hang.md"))
        self.ship("v3")
        self.assertEqual(self.api.install(PACK, self.pack, None)["brains_khac"], ["Cá nhân", "Shop"])

    def test_5_2c_gone_brains_are_forgotten(self):
        third = self.tmp / "Ba"
        third.mkdir()
        for brain in (self.other, third, self.brain):
            self.install(brain)
        shutil.rmtree(self.other)
        shutil.rmtree(third / "agents"), shutil.rmtree(third / "workflows"), shutil.rmtree(third / "skills")
        self.assertEqual(self.install()["brains_khac"], [])
        self.assertEqual(list(self.ledger()["brains"]), [str(self.brain)])
        self.assertFalse(self.other.exists() or (third / "agents").exists())

    def test_5_2d_two_spellings(self):
        self.install()
        spelled = [str(self.brain) + os.sep, str(self.other / ".." / "Shop")]
        if os.name == "nt":
            spelled += [str(self.brain).upper(), str(self.brain).replace("\\", "/")]
        for path in spelled:
            out = self.install(path)
            self.assertEqual((len(out["cap_nhat"]), out["brains_khac"]), (3, []))
            self.assertTrue(self.api.status(PACK, path)["dang_mo"])
        self.assertEqual(len(self.ledger()["brains"]), 1)


class Questions(Base):
    def test_5_3_status(self):
        self.install()
        self.install(self.other)
        self.agent_file.unlink()
        self.assertEqual(self.api.status(PACK, self.brain),
                         {"con": 5, "tong": 6, "brains": [str(self.brain), str(self.other)], "dang_mo": True})
        self.assertFalse(self.api.status(PACK, self.tmp / "khac")["dang_mo"])
        self.assertEqual(self.api.status("chua-cai")["tong"], 0)

    def test_5_3_placed_agents(self):
        self.put(self.pack / "agents/kho.md", agent("kho"))
        self.install()
        self.assertEqual(self.api.placed_agents(self.brain), {"ban-hang": PACK, "kho": PACK})
        self.put(self.agent_file, "chủ sửa")
        self.assertEqual(self.api.placed_agents(self.brain), {"kho": PACK})
        self.assertEqual(self.api.placed_agents(self.other), {})

    def test_8_damaged_ledger_never_raises(self):
        self.install()
        for junk in ("", "{", "[]", "null", '{"brains": 3, "brain": 4, "items": []}', '{"brains": {"x": 1}}',
                     '{"brains": {"x": {"items": {"agents/a": 5, "agents/b": {"hash": "h", "slug": "../b"}}}}}'):
            with self.subTest(junk=junk):
                self.put(self.ledger_file(), junk)
                self.assertEqual(self.api.status(PACK, self.brain)["con"], 0)
                self.assertEqual(self.api.placed_agents(self.brain), {})
                self.assertEqual(self.api.preview_removal(PACK)["xoa"], [])
        self.assertEqual(self.api.status("../x")["tong"], 0)
        self.assertTrue(self.api.remove("../x")["loi"])

    def test_8_lost_ledger_makes_no_duplicates(self):
        def assign(path, keep):
            Path(path).write_bytes(Path(path).read_bytes().replace(b"name:", b"model: may-a\nname:", 1))
        self.put(self.brain / "workflows/chot-don.md", "của chủ")
        self.install(api=self.make(assign_model=assign))
        self.put(self.ledger_file(), "hỏng")
        out = self.install()
        self.assertEqual((self.keys(out["cap_nhat"]), out["doi_ten"]), (self.ALL, []))
        self.assertIn("model: may-a", self.get(self.agent_file))

    def test_8_power_cut_between_swap_and_ledger(self):
        self.install()
        self.ship("v2")
        real = self.api._record

        def cut(*_args):
            raise KeyboardInterrupt
        self.api._record = cut
        with self.assertRaises(KeyboardInterrupt):
            self.api.install(PACK, self.pack, self.brain)
        self.api._record = real
        self.assertIn("v2", self.get(self.agent_file))
        self.ship("v3")
        self.assertEqual(self.keys(self.install()["cap_nhat"]), self.ALL)

    def test_8_ledger_write_failure_keeps_the_old_one(self):
        self.install()
        before, real = self.get(self.ledger_file()), pack_content.os.replace

        def refuse(src, dst):
            if str(dst).endswith(".json"):
                raise OSError("đĩa đầy")
            real(src, dst)
        pack_content.os.replace = refuse
        try:
            self.assertTrue(self.install()["loi"])
        finally:
            pack_content.os.replace = real
        self.assertEqual(self.get(self.ledger_file()), before)
        self.assertEqual(len(list(self.ledger_file().parent.iterdir())), 1)

    def test_8_english_and_no_long_dash(self):
        self.install()
        self.put(self.agent_file, "sửa")
        out = self.install(api=self.make(say=lambda vi, en: en))
        self.assertIn("You edited", out["bo_qua"][0]["vi_sao"])
        for path in (Path(pack_content.__file__), Path(__file__)):
            self.assertNotIn(chr(0x2014), self.get(path))


class Removing(Base):
    def mirror(self, *parts, text=None):
        target = self.brain.joinpath(".claude", "skills", *parts)
        if text is None:
            shutil.copytree(self.pack / "skills/tinh-gia", target)
        else:
            self.put(target / "SKILL.md", text)
        return target

    def test_5_4a_preview_matches_removal(self):
        self.install()
        self.install(self.other)
        self.put(self.agent_file, "chủ sửa")
        (self.other / "workflows/chot-don.md").unlink()
        plan = self.api.preview_removal(PACK)
        self.assertEqual((plan["brain"], plan["brains"]), (str(self.brain), [str(self.brain), str(self.other)]))
        self.assertEqual(plan["giu"], [{"khoa": "agents/ban-hang", "slug": "ban-hang", "loai": "agents",
                                        "duong": str(self.agent_file), "brain": str(self.brain)}])
        self.assertEqual(len(plan["xoa"]), 4)
        self.assertTrue(self.skill.exists())
        out = self.api.remove(PACK)
        self.assertEqual((set(out["da_xoa"]), out["giu_lai"], out["loi"]), (set(self.ALL), ["agents/ban-hang"], []))
        self.assertEqual(self.get(self.agent_file), "chủ sửa")
        self.assertFalse(self.skill.exists() or (self.other / "agents/ban-hang.md").exists())
        self.assertFalse((self.brain / ".naota-goi-tam").exists())

    def test_5_4b_disabled_skill_and_mirrors(self):
        self.install()
        off = self.brain / "skills/.disabled/tinh-gia"
        off.parent.mkdir()
        self.skill.rename(off)
        on_mirror, off_mirror = self.mirror("tinh-gia"), self.mirror(".disabled", "tinh-gia")
        bystander = self.mirror("cua-chu", text="kỹ năng riêng")
        self.api.remove(PACK)
        self.assertFalse(off.exists() or on_mirror.exists() or off_mirror.exists())
        self.assertTrue(bystander.exists())

    def test_5_4b_changed_mirror_stops_running_but_keeps_text(self):
        self.install()
        mirror = self.mirror("tinh-gia", text="chủ viết thẳng vào bản soi")
        self.api.remove(PACK)
        self.assertFalse(mirror.exists())
        self.assertIn("chủ viết", self.get(self.brain / ".claude/skills-da-go/tinh-gia/SKILL.md"))

    def test_5_4b_invalid_name_leaves_mirror(self):
        self.install()
        mirror = self.mirror("tinh-gia")
        self.make(skill_name_ok=lambda n: False).remove(PACK)
        self.assertTrue(mirror.exists())

    def test_5_4c_nothing_outside_the_brain(self):
        self.install()
        outside = self.tmp / "ngoai"
        shutil.copytree(self.skill, outside / "tinh-gia")
        shutil.rmtree(self.skill)
        link_dir(self.skill, outside / "tinh-gia")
        (self.brain / ".claude/skills").mkdir(parents=True)
        link_dir(self.brain / ".claude/skills/tinh-gia", outside / "tinh-gia")
        self.assertEqual(self.api.remove(PACK)["giu_lai"], ["skills/tinh-gia"])
        self.assertTrue((outside / "tinh-gia/SKILL.md").exists())

    def test_5_4c_linked_mirror_is_only_unlinked(self):
        self.install()
        shutil.copytree(self.skill, self.tmp / "ngoai")
        (self.brain / ".claude/skills").mkdir(parents=True)
        link = self.brain / ".claude/skills/tinh-gia"
        link_dir(link, self.tmp / "ngoai")
        self.assertIn("skills/tinh-gia", self.api.remove(PACK)["da_xoa"])
        self.assertFalse(os.path.lexists(link))
        self.assertTrue((self.tmp / "ngoai/SKILL.md").exists())

    def test_5_4d_ledger_forgotten(self):
        self.install()
        self.put(self.agent_file, "chủ sửa")
        self.api.remove(PACK)
        self.assertFalse(self.ledger_file().exists())
        self.assertEqual(self.api.remove(PACK), {"da_xoa": [], "giu_lai": [], "loi": []})

    @unittest.skipUnless(os.name == "nt", "only Windows locks open files")
    def test_5_4d_locked_item_can_be_retried(self):
        self.install()
        with open(self.skill / "phu/gia.txt", "rb"):
            out = self.api.remove(PACK)
            self.assertEqual((out["da_xoa"], len(out["loi"])), (self.ALL[:2], 1))
            self.assertTrue((self.skill / "SKILL.md").exists())
        self.assertEqual(self.api.remove(PACK)["da_xoa"], ["skills/tinh-gia"])


if __name__ == "__main__":
    unittest.main()
