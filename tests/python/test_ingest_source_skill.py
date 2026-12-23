"""Contract checks for the ingest-source system skill. Run: python tests/run.py ingest_source_skill"""
from _paths import ROOT
import re
import sys
import unittest

sys.stdout.reconfigure(encoding="utf-8")
SKILL_DIR = ROOT / ".claude" / "skills" / "ingest-source"
SRC = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
USAGE_HEADINGS = ("when to use", "kích hoạt khi", "dùng khi nào", "khi nào dùng", "khi nào kích hoạt")


def front_matter(text):
    """Read a flat YAML block; reject a bare value holding a colon."""
    m = re.match(r"---\n(.*?)\n---(?:\n|$)", text, re.S)
    if not m:
        raise ValueError("no front matter at line 1")
    out = {}
    for line in m.group(1).split("\n"):
        k, sep, v = line.partition(":")
        if not sep or not re.fullmatch(r"[a-z_]+", k):
            raise ValueError("bad line: " + line)
        v = v.strip()
        if v.startswith('"'):
            if not re.fullmatch(r'"[^"]*"', v):
                raise ValueError("bad quote: " + line)
            v = v[1:-1]
        elif not v.startswith("[") and (": " in v or " #" in v):
            raise ValueError("needs double quotes: " + line)
        out[k] = v
    return out


def usage_section(text):
    parts = re.split(r"(?m)^(?=#{1,3} )", text)
    return next(k for k in parts if any(c in k.split("\n")[0].lower() for c in USAGE_HEADINGS))


BLOCKS = re.findall(r"```\n(.*?)\n```", SRC, re.S)


class Checks(unittest.TestCase):
    def test_front_matter(self):
        d = front_matter(SRC)
        self.assertEqual(d["name"], "Ingest Source")
        self.assertEqual(d["group"], "AI")
        for k in ("description", "description_en"):
            self.assertTrue(20 < len(d[k]) <= 150, (k, len(d[k])))
        self.assertFalse(d["description"].lower().startswith(("dùng", "sử dụng", "kỹ năng")))

    def test_reader_rejects_broken_yaml(self):
        for bad in ("x\n---\na: b\n---\n", "---\na: b: c\n---\n", '---\na: "b\n---\n'):
            with self.assertRaises(ValueError):
                front_matter(bad)

    def test_long_dash_and_size(self):
        for f in SKILL_DIR.glob("*"):
            if f.name in ("SKILL.md", "quyet-dinh.md", "hoi.md", "doi-chieu.md", "cach-noi.md"):
                self.assertNotIn(chr(0x2014), f.read_text(encoding="utf-8"), f.name)
        self.assertLessEqual(len(SRC), 14000)
        self.assertEqual(SRC.count("```") % 2, 0)

    def test_usage_section(self):
        m = usage_section(SRC)
        self.assertLessEqual(len(m), 1500)
        for s in ("PDF", "Zoom", "chat", "Turn this", "/ingest-source", "notes", "query-wiki", "lint-wiki"):
            self.assertIn(s, m)

    def test_source_template(self):
        d = front_matter(next(k for k in BLOCKS if "type: source" in k))
        self.assertEqual((d["type"], d["status"]), ("source", "unprocessed"))
        self.assertTrue({"source_kind", "created", "url", "original"} <= set(d))
        for s in ("article", "book", "podcast", "video", "own-note", "screenshot", "chat"):
            self.assertIn(f"`{s}`", SRC)
        for s in ("status: processed", "status: skipped", "processed_at:", "wiki_links:", 'note: "'):
            self.assertIn(s, SRC)

    def test_wiki_template(self):
        k = next(k for k in BLOCKS if "type: wiki" in k)
        d = front_matter(k)
        self.assertEqual(set(d), {"type", "status", "tags", "created", "updated", "source", "aliases"})
        self.assertEqual((d["type"], d["status"]), ("wiki", "active"))
        self.assertTrue(d["tags"].startswith("[wiki, "))
        self.assertRegex(d["source"], r'^\["\[\[.+\]\]"\]$')
        self.assertIn("Còn gọi là:", k)
        for line in k.split("\n"):
            if line.startswith("- ") and "Điểm đặt" not in line:
                self.assertRegex(line, r"\(\[\[.+?\]\].*\)$")

    def test_navigation_files(self):
        self.assertIn("## [YYYY-MM-DD] ingest | <tên nguồn>", SRC.split("\n"))
        self.assertIn("- [ ] (YYYY-MM-DD) [[Tên trang]]: <điều chưa rõ> - status: open", SRC)
        self.assertIn("## Mâu thuẫn", SRC.split("\n"))
        for s in ("`index.md`", "`log.md`", "`_open-questions.md`", "`CLAUDE.md`", "`AGENTS.md`",
                  "`sources/`", "`wiki/`", "`attachments/`", "`06 - Sources`", "![[", "[[nhóm/Tên trang]]",
                  "`naota_wiki`", "op=map", "op=search", "op=read"):
            self.assertIn(s, SRC)

    def test_closing_order(self):
        books = SRC[SRC.index("## 4."):SRC.index("## 5.")]
        order = [books.index(s) for s in ("**`index.md`**", "**`_open-questions.md`**", "**`log.md`**",
                                    "**Kiểm lại**", "`status: processed`")]
        self.assertEqual(order, sorted(order))


    def test_n36_report_says_what_the_source_says(self):
        """N36: report carries main ideas + takeaway, log keeps the takeaway, skipped sources need neither."""
        report_part = SRC[SRC.index("## 5."):]
        quote = [l for l in report_part.split("\n") if l.startswith("> ")]
        self.assertLessEqual(len(quote), 6)  # the report stays "about 6 lines" (N5)
        said = [l for l in quote if l.startswith("> Tài liệu nói: ")]
        self.assertEqual(len(said), 1)
        ideas, sep, takeaway = said[0].partition(" Đáng nhớ nhất: ")
        self.assertTrue(sep and takeaway.strip())
        self.assertTrue(1 <= len(ideas.split(";")) <= 3)
        rule = report_part.split("\n")[-1] if not report_part.endswith("\n") else report_part.split("\n")[-2]
        for s in ('"Tài liệu nói"', "ba ý chính", "đáng nhớ nhất", "nhật ký", "luật 5", "không chắc hơn nguồn",
                  "Nguồn bỏ qua: chỉ lý do"):
            self.assertIn(s, rule)
        self.assertIn("Chỉ nói điều nguồn nói", SRC)  # rule 5 is what the report line points at
        log = next(k for k in BLOCKS if k.startswith("## [YYYY-MM-DD] ingest"))
        self.assertIn("- Rút ra: <điều đáng nhớ nhất, một câu>", log.split("\n"))
        skip = next(l for l in SRC.split("\n") if l.startswith("**Đáng cất không?**"))
        self.assertNotIn("Rút ra", skip)
        self.assertLessEqual(len(SRC), 12000)  # ceiling set in quyet-dinh.md, not raised


if __name__ == "__main__":
    print("SKILL.md:", len(SRC), "chars; usage section:", len(usage_section(SRC)))
    unittest.main()
