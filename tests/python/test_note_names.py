"""Link extraction, name comparison, folder labels, and safe importing."""
import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import os
import subprocess
import sys
import unicodedata
import unittest

from note_names import extract_link_targets, folder_label, name_key

NFC = unicodedata.normalize("NFC", "Mùa gặt")
NFD = unicodedata.normalize("NFD", "Mùa gặt")


class LinkTargets(unittest.TestCase):
    def test_h3_link_shapes(self):
        text = "[[Tên]] [[thư mục/Sổ Tay]] [[Kế hoạch|chữ khác]] [[Đất phèn#mục]] [[a/b/Sâu#x|y]]"
        self.assertEqual(extract_link_targets(text), ["tên", "sổ tay", "kế hoạch", "đất phèn", "sâu"])

    def test_h3_each_name_once_case_insensitive(self):
        self.assertEqual(extract_link_targets("[[Sổ tay]] [[SỔ TAY]] [[sổ tay|x]]"), ["sổ tay"])

    def test_h3_table_pipe_suffix_and_heading_only(self):
        self.assertEqual(extract_link_targets("| [[Tên\\|bí danh]] | [[Ghi.MD]] | [[#mục]] |"), ["tên", "ghi"])

    def test_h4_fenced_code_is_not_a_link(self):
        text = "Đầu [[Thật]]\n```bash\nif [[ $so -gt 3 ]]; then\n```\n~~~\n[[trong rào]]\n~~~\nCuối [[Sau]]"
        self.assertEqual(extract_link_targets(text), ["thật", "sau"])

    def test_h4_longer_fence_and_unclosed_fence(self):
        text = "````\n```\n[[trong]]\n```\n[[vẫn trong]]\n````\n[[ngoài]]\n~~~\n[[chưa đóng]]\n"
        self.assertEqual(extract_link_targets(text), ["ngoài"])

    def test_h4_inline_code_is_not_a_link(self):
        text = "Lệnh `[[ $so -gt 3 ]]` và ``[[ `x` ]]`` rồi [[Thật]] `mã` [[Nữa]]"
        self.assertEqual(extract_link_targets(text), ["thật", "nữa"])

    def test_h4_stray_backtick_does_not_swallow_later_links(self):
        text = "Một dấu ` lẻ ở đây\n\nĐoạn sau có [[Thật]] và `mã`."
        self.assertEqual(extract_link_targets(text), ["thật"])

    def test_h24_split_and_joined_accents_are_one_name(self):
        self.assertEqual(extract_link_targets(f"[[{NFD}]] [[{NFC}]]"), [NFC.lower()])
        self.assertEqual(name_key(NFD), name_key(NFC))
        self.assertEqual(name_key(NFD.upper()), NFC.lower())

    def test_h26_example_and_empty_inputs(self):
        self.assertEqual(extract_link_targets("Xem [[Kho/Đất phèn#pH|đất]] và [[SỔ TAY]]"), ["đất phèn", "sổ tay"])
        for nothing in (None, "", "   ", b"", 0, [], {"a": 1}):
            self.assertEqual(extract_link_targets(nothing), [])
        self.assertEqual(extract_link_targets("[[Đất phèn]]".encode("utf-8")), ["đất phèn"])
        self.assertEqual(extract_link_targets("[[]] [[ ]] [[|x]] [[a\nb]]"), [])


class FolderLabels(unittest.TestCase):
    def test_h29_ordinals_are_dropped_only_with_a_separator(self):
        cases = {
            "04 - Kỹ thuật": "Kỹ thuật", "03_Khách hàng": "Khách hàng", "2. Nháp": "Nháp",
            "1) Việc": "Việc", "10-Lưu": "Lưu",
            "2024 Hoá đơn": "2024 Hoá đơn", "2024": "2024", "2024-12": "2024-12",
            "3D mẫu": "3D mẫu", "1.5 kế hoạch": "1.5 kế hoạch", "Kỹ thuật": "Kỹ thuật",
        }
        for name, shown in cases.items():
            self.assertEqual(folder_label(name), shown, name)

    def test_h24_label_is_joined_form(self):
        self.assertEqual(folder_label("01 - " + NFD), NFC)


class SafeImport(unittest.TestCase):
    def test_h27_modules_load_without_optional_or_web_libraries(self):
        code = (
            "import sys\n"
            "for name in ('watchfiles', 'fastapi', 'starlette', 'httpx'):\n"
            "    sys.modules[name] = None\n"  # importing any of them now fails
            "import note_names, note_scan, note_live, graph_api\n"
            "print(note_names.extract_link_targets('[[A]]'))\n"
        )
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                              cwd=str(_paths.SERVER))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("['a']", done.stdout)


if __name__ == "__main__":
    unittest.main()
