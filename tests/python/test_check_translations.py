"""Tests of the tool and both gates through their command lines; each names the behaviour codes it covers."""
import functools, hashlib, os, posixpath, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
TOOL, WORKFLOW = "tools/check_translations.py", ".github/workflows/translations.yml"
PAGES_GATE, DOCS_GATE = "tests/python/test_translated_pages.py", "tests/python/test_docs_bilingual.py"
SEAM, SELF = "tests/python/app_counts.py", "tests/python/test_check_translations.py"
TMP = tempfile.mkdtemp(dir=os.environ.get("TRANSLATION_TEST_TMP"))
TABLE = [  # H30, typed from the spec: code, name, flag image, flag emoji, sentence
    ("en", "English", "gb", "🇬🇧", "Available in 12 languages"), ("vi", "Tiếng Việt", "vn", "🇻🇳", "Có 12 thứ tiếng"),
    ("zh", "简体中文", "cn", "🇨🇳", "提供 12 种语言"), ("es", "Español", "es", "🇪🇸", "Disponible en 12 idiomas"),
    ("ja", "日本語", "jp", "🇯🇵", "12 言語で読めます"), ("hi", "हिन्दी", "in", "🇮🇳", "12 भाषाओं में उपलब्ध"),
    ("pt-BR", "Português", "br", "🇧🇷", "Disponível em 12 idiomas"), ("ko", "한국어", "kr", "🇰🇷", "12개 언어로 제공"),
    ("ru", "Русский", "ru", "🇷🇺", "Доступно на 12 языках"), ("de", "Deutsch", "de", "🇩🇪", "In 12 Sprachen verfügbar"),
    ("fr", "Français", "fr", "🇫🇷", "Disponible en 12 langues"), ("id", "Bahasa Indonesia", "id", "🇮🇩", "Tersedia dalam 12 bahasa"),
]
ALL, SMALL, STAMP = tuple(row[0] for row in TABLE), ("en", "vi", "de"), "<!-- translated-from: {} sha256:000000 -->\n"
PAGE = ("# NAOTA\n\n[English](x) · [Tiếng Việt](y) · z{tail}\n\n## Start\n\n[jump](#start) says: {says}. "
        "Sample `[x](nowhere.md)`:\n\n```\n![sample](attachments/none.png)\n## Not a section\n```\n")
TAIL = " · [🌍 Help translate](https://example.org/help)"
TWINS = [("DEPLOY.md", "DEPLOY.en.md"), ("docs/i18n/vi/CONTRIBUTING.md", "CONTRIBUTING.md"),
         ("docs/README.md", "docs/en/README.md"), ("docs/giay-phep-ben-thu-ba.md", "docs/en/third-party-licenses.md"),
         ("docs/01-cai-dat.md", "docs/en/01-install.md"), ("docs/02-mo-hinh.md", "docs/en/02-models.md"),
         ("docs/02-nhom.md", "docs/en/02-groups.md")]  # H35: one number, two chapters


def put(repo, path, text):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_bytes(text.encode("utf-8"))


def get(repo, path):
    return (repo / path).read_bytes().decode("utf-8")


def swap(repo, path, old, new):
    assert old in get(repo, path), (path, old)
    put(repo, path, get(repo, path).replace(old, new, 1))


def run(repo, script, *args, cwd=None, **env):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "GITHUB_STEP_SUMMARY": "", **env}
    done = subprocess.run([sys.executable, str(repo / script), *args], cwd=cwd or repo, env=env, capture_output=True)
    return (done.returncode, *(s.decode("utf-8", "replace").replace("\r\n", "\n") for s in (done.stdout, done.stderr)))


def red(repo, gate, *needles):
    code, _, err = run(repo, gate)
    assert code == 1 and all(needle in err for needle in needles), (code, err)
    return err


def home(kind, code):
    return {"READMEen": "README.en.md", "QUICKSTARTen": "QUICKSTART.en.md", "QUICKSTARTvi": "QUICKSTART.md"}.get(
        kind + code, f"docs/i18n/{code}/{kind}.md")


def drawn(kind, code, codes=ALL, tail=TAIL):
    """Flag row and bar of one page, from the forms of H31 and H32 and not from the tool."""
    page, items, row = home(kind, code), [], []
    to = lambda target: posixpath.relpath(target, posixpath.dirname(page) or ".")
    for other, name, flag, emoji, sentence in (line for line in TABLE if line[0] in codes):
        href, src, icon = to(home(kind, other)), to(f"docs/assets/flags/{flag}.svg"), f"{emoji} " if kind == "README" else ""
        items.append(f"{icon}**{name}**" if other == code else f"[{icon}{name}]({href})")
        row.append(f'<img src="{src}" alt="{name}" title="{name}" width="30">' if other == code else
                   f'<a href="{href}" title="{name}"><img src="{src}" alt="{name}" width="30"></a>')
    if kind == "QUICKSTART":
        return "", f"*{' · '.join(items)}*"
    says = next(line[4] for line in TABLE if line[0] == code).replace("12", str(len(codes)))
    head = f'<!-- flags:start -->\n<p align="center">\n<strong>🌐 {says}</strong><br><br>\n'
    return head + "\n".join(row) + "\n</p>\n<!-- flags:end -->\n", " · ".join(items) + tail


def files(repo):
    return {path: path.read_bytes() for path in repo.rglob("*") if path.is_file()}


@functools.lru_cache(maxsize=None)
def base(codes):
    repo, stamped = Path(tempfile.mkdtemp(dir=TMP)), []
    for path in (TOOL, PAGES_GATE, DOCS_GATE):
        put(repo, path, get(HERE, path))
    put(repo, SEAM, "ai_provider_count = lambda root: 11\nsidebar_group_count = lambda root: 4\n")
    for row in TABLE:
        put(repo, f"docs/assets/flags/{row[2]}.svg", "<svg/>")
    for code in codes:
        says = "11 nhà cung cấp, **4 nhóm**" if code == "vi" else "11 providers, **4 groups**"
        for kind, tail in (("README", TAIL), ("QUICKSTART", "")):
            head = "" if code in ("en", "vi") else STAMP.format(home(kind, "en"))
            stamped += [home(kind, code)] if head else []
            put(repo, home(kind, code), head + PAGE.format(tail=tail, says=says))
    put(repo, "README.md", "# NAOTA\n\n[Tiếng Việt](docs/i18n/vi/README.md) [English](README.en.md)\n")
    for a, b in TWINS:
        for page, other in ((a, b), (b, a)):
            put(repo, page, f"# T\n\n[other]({posixpath.relpath(other, posixpath.dirname(page) or '.')})\n\n## S\n")
    assert run(repo, TOOL, "--bars")[0] == 0 and run(repo, TOOL, "--stamp", *stamped)[0] == 0
    return repo


def fresh(codes=ALL):
    return Path(shutil.copytree(base(codes), tempfile.mkdtemp(dir=TMP), dirs_exist_ok=True))


def test_H1_H2_H24_fingerprint_contract():
    repo, copy = fresh(SMALL), "docs/i18n/de/TEA.md"
    tea = ("# Trà Sen\n<!-- flags:start -->\n<p>co</p>\n<!-- flags:end -->\n\n"
           "[English](a) · [Tiếng Việt](b) · [Polski](c)\nUống nóng.\n")
    put(repo, "tea.md", tea)
    put(repo, copy, STAMP.format("tea.md"))
    assert run(repo, TOOL, "--stamp", copy)[0] == 0 and "tea.md sha256:c3880c6a168a -->" in get(repo, copy)
    put(repo, "tea.md", tea.replace("<p>co</p>", "<p>x</p>\n<p>y</p>").replace("(c)", "(c) · [Dansk](d)").replace("\n", "\r\n"))
    assert f"ok             {copy}\n" in run(repo, TOOL)[1]  # flags, languages, Windows endings: unchanged
    put(repo, "tea.md", tea.replace(" · [Polski](c)", ""))  # one separator: an ordinary line now
    assert f"stale          {copy}  (tea.md changed: stamped c3880c6a168a, now " in run(repo, TOOL)[1]


def test_H25_stamps_of_earlier_versions_and_windows_console():
    repo, full = fresh(SMALL), hashlib.sha256(b"x\n").hexdigest()
    put(repo, "x.md", "x\n")
    old = {"A": (f"<!--translated-from:x.md sha256:{full}-->", "ok"), "B": (f"<!--   translated-from:   x.md   sha256:{full[:12].upper()}   -->", "ok"),
           "C": (f"<!-- translated-from: x.md sha256:{full[:12]}ffff -->", "ok"), "D": (f"<!-- translated-from: x.md sha256:{full[:11]} -->", "stale"),
           "E": (f"<!-- translated-from: x.md sha256:{full[:6]} -->", "stale"), "F": (f"<!-- translated-from: x.md sha256:{full[:5]} -->", "no-stamp"),
           "G": (f"<!-- translated-from: x.md sha256:{full}0 -->", "no-stamp"), "H": (f"\n<!-- translated-from: x.md sha256:{full} -->", "no-stamp")}
    for name, (line, _) in old.items():
        put(repo, f"docs/i18n/old/{name}.md", line + "\ntext\n")
    states = dict(line.split()[1::-1] for line in run(repo, TOOL)[1].splitlines()[:-1])
    assert all(states[f"docs/i18n/old/{name}.md"] == state for name, (_, state) in old.items()), states
    put(repo, "docs/i18n/ko/설치.md", "x\n")  # a console that cannot show Korean must not kill the command
    code, out, _ = run(repo, TOOL, PYTHONIOENCODING="cp1252")
    assert code == 0 and "no-stamp       docs/i18n/ko/\\uc124\\uce58.md" in out, out


def test_H3_H4_H26_H27_report():
    repo = fresh(SMALL)
    swap(repo, "README.en.md", "says:", "said:")  # example 1: README copies go stale, QUICKSTART copies stay
    for path, text in (("docs/i18n/vi/EXTRA.md", "handwritten"), ("docs/i18n/xx/B.md", "plain"), ("docs/i18n/xx/deep/D.md", "x"),
                       ("docs/i18n/xx/A.md", STAMP.format("gone.md")), ("docs/i18n/xx/C.md", STAMP.format("../out.md")), ("docs/i18n/xx/n.txt", "x")):
        put(repo, path, text)
    code, out, _ = run(repo, TOOL)
    assert code == 0 and [line.split("  (")[0].split() for line in out.splitlines()] == [
        ["ok", "docs/i18n/de/QUICKSTART.md"], ["stale", "docs/i18n/de/README.md"], ["source-missing", "docs/i18n/xx/A.md"],
        ["no-stamp", "docs/i18n/xx/B.md"], ["source-missing", "docs/i18n/xx/C.md"], "1 of 5 translations up to date".split()], out
    assert "gone.md does not exist" in out and "../out.md points outside the repository" in out


def test_H6_H27_github_notices_summary_and_workflow():
    repo = fresh(SMALL)
    put(repo, "sum.md", "earlier\n")
    code, out, _ = run(repo, TOOL, "--github", GITHUB_STEP_SUMMARY=str(repo / "sum.md"))
    assert code == 0 and "::warning" not in out and get(repo, "sum.md") == "earlier\n## Translations\n\nAll 2 translations are up to date.\n"
    swap(repo, "QUICKSTART.en.md", "says:", "said:")
    code, out, _ = run(repo, TOOL, "--github", GITHUB_STEP_SUMMARY=str(repo / "sum.md"))
    assert code == 0 and "::warning file=docs/i18n/de/QUICKSTART.md,line=1::Translation stale: QUICKSTART.en.md changed" in out
    assert "## Translations\n\n1 of 2 translations need an update.\n\n- `docs/i18n/de/QUICKSTART.md`: stale, " in get(repo, "sum.md")
    assert run(repo, TOOL, "--github")[0] == 0  # no summary variable: that part is skipped
    flow = get(HERE, WORKFLOW)
    for needed in ("push:", "branches: [main]", "pull_request:", "workflow_dispatch:", "README.en.md", "QUICKSTART.en.md",
                   "docs/i18n/**", TOOL, WORKFLOW, "run: python tools/check_translations.py --github", "\nname: Translations\n",
                   "\n    name: Stale translations\n", "uses: actions/checkout@v4\n", "uses: actions/setup-python@v5\n", 'python-version: "3.12"\n'):
        assert needed in flow, needed
    assert "continue-on-error" not in flow


def test_size_ceilings_of_section_5():
    lines = lambda *paths: sum(bool(line.strip()) for path in paths for line in get(HERE, path).splitlines())
    assert lines(TOOL) <= 300 and lines(WORKFLOW) <= 45 and lines(PAGES_GATE, DOCS_GATE, SEAM, SELF) <= 500


def test_H5_H28_stamp_changes_line_one_only():
    repo, page, body = fresh(SMALL), "docs/i18n/de/README.md", "Zeile eins\r\nZeile zwei\nEnde"
    put(repo, page, f"<!--  translated-from:  README.en.md   sha256:{'a' * 64} -->\r\n{body}")
    put(repo, "docs/i18n/de/PLAIN.md", "# no stamp\n")
    code, out, err = run(repo, TOOL, "--stamp", "README.md", "PLAIN.md", cwd=repo / "docs/i18n/de")
    assert code == 1 and "PLAIN.md: no stamp on line 1" in err and get(repo, "docs/i18n/de/PLAIN.md") == "# no stamp\n"
    first, rest = get(repo, page).split("\r\n", 1)
    assert rest == body and re.fullmatch(r"<!--  translated-from:  README\.en\.md   sha256:[0-9a-f]{12} -->", first), first
    assert f"ok             {page}\n" in run(repo, TOOL)[1]


def test_H8_H10_H11_H19_H30_to_H34_clean_repo_and_exact_bars_on_all_24_pages():
    repo = fresh()  # clean: code samples (H16, H19), two chapters numbered 02 (H35), proper names (H21) all pass
    for page, text in ((home(kind, code), "\n".join(drawn(kind, code)).lstrip()) for kind in ("README", "QUICKSTART") for code in ALL):
        assert f"# NAOTA\n\n{text}\n\n## Start" in get(repo, page), page
        put(repo, page, get(repo, page).replace(text, text.replace("\n", "\r\n")))  # a page mixing line endings stays as it is
    before = files(repo)
    assert run(repo, PAGES_GATE)[::2] == run(repo, DOCS_GATE)[::2] == (0, ""), (run(repo, PAGES_GATE), run(repo, DOCS_GATE))
    assert run(repo, TOOL, "--bars", "--check") == run(repo, TOOL, "--bars") == (0, "", "") and files(repo) == before


def test_H24_H41_the_table_row_is_the_writers():
    repo, page, row = fresh(SMALL), "docs/i18n/de/README.md", "\n| **Page** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇩🇪 Deutsch |\n"
    linked = "\nPage | [English](a) · [Tiếng Việt](b) · [Deutsch](c)\n"  # still a table row
    for name in ("README.en.md", page):
        put(repo, name, get(repo, name) + row + linked)
    assert run(repo, TOOL, "--stamp", page)[0] == 0 and run(repo, TOOL, "--bars") == (0, "", "")
    swap(repo, "README.en.md", "🇩🇪 Deutsch |", "🇩🇪 Deutsch · 🇵🇱 Polski |")
    assert f"ok             {page}\n" in run(repo, TOOL)[1]  # one more name in the row: nobody goes stale
    whole, bar = get(repo, page), drawn("README", "de", SMALL)[1]
    swap(repo, page, "[🇻🇳 Tiếng Việt](../vi/README.md) · ", "")  # damaged, still a bar
    assert run(repo, TOOL, "--bars") == (0, page + "\n", "") and get(repo, page) == whole
    swap(repo, page, bar + "\n", "")
    before = files(repo)
    code, out, err = run(repo, TOOL, "--bars")
    assert (code, out) == (0, "") and f"{page}: no language bar found" in err and files(repo) == before
    red(repo, PAGES_GATE, f"{page}: no language bar found")


def test_H38_gate_catches_every_damaged_bar():
    row, bar = drawn("README", "en")
    es, ja = (f"[{name}](docs/i18n/{code}/QUICKSTART.md)" for name, code in (("Español", "es"), ("日本語", "ja")))
    redrawn = [("docs/i18n/ko/README.md", "[🇩🇪 Deutsch](../de/README.md) · ", ""), ("docs/i18n/ja/QUICKSTART.md", "[Tiếng Việt](../../../QUICKSTART.md) · ", ""),
               ("QUICKSTART.md", f"{es} · {ja}", f"{ja} · {es}"), ("README.en.md", "[🇫🇷 Français](docs/i18n/fr/", "[🇫🇷 Français](docs/i18n/id/"),
               ("docs/i18n/es/README.md", drawn("README", "es")[0].splitlines(True)[5], ""), ("docs/i18n/vi/README.md", "Có 12", "Có 11"), ("README.en.md", row + "\n", ""),
               ("README.en.md", f"{row}\n{bar}\n", f"{bar}\n\n{row}")]
    by_hand = [("README.en.md", bar, ""), ("docs/i18n/ru/QUICKSTART.md", drawn("QUICKSTART", "ru")[1], ""), ("docs/i18n/vi/README.md", "<!-- flags:end -->\n", "")]
    for page, old, new in redrawn + by_hand:
        repo, whole = fresh(), get(base(ALL), page)
        swap(repo, page, old, new)
        before, hand = files(repo), (page, old, new) in by_hand
        err = red(repo, PAGES_GATE, f"{page}: ", "check_translations.py --bars")
        assert files(repo) == before and ("by hand" in err) == hand, (page, old, err)
        run(repo, TOOL, "--bars")  # the advice works, or the page is left alone
        assert files(repo) == before if hand else get(repo, page) == whole, (page, old)


def test_H4_H25_H39_gate_catches_broken_stamps_only():
    for kind, wrong in (("README", "QUICKSTART.en.md"), ("QUICKSTART", "README.en.md")):
        repo, page, right = fresh(), home(kind, "fr"), home(kind, "en")
        body = get(repo, page).split("\n", 1)[1]
        for source, digits, why in ((right, 5, "malformed"), (right, 65, "malformed"), ("gone.md", 12, "gone.md does not exist"), (wrong, 12, f"it names {wrong}"),
                                    (right, 0, "missing"), (right, 6, ""), (right, 11, ""), (right, 12, "")):
            put(repo, page, (f"<!-- translated-from: {source} sha256:{'a' * digits} -->\n" if digits else "") + body)
            gate = run(repo, PAGES_GATE)
            assert run(repo, TOOL)[0] == 0 and gate[0] == bool(why), (source, digits, gate)
            assert not why or f"{page}: bad stamp" in gate[2] and why in gate[2] and f"translated-from: {right}" in gate[2], gate


def test_H9_H12_H29_H33_existing_pages_and_a_half_added_language():
    repo, page, hand = fresh(SMALL), "docs/i18n/de/README.md", "\n".join(drawn("README", "de", SMALL))
    put(repo, page, f"{STAMP.format('README.en.md')}# Hallo\n\n{hand}\n\nText".replace("\n", "\r\n"))  # typed by hand
    before = (repo / page).read_bytes()
    assert run(repo, TOOL, "--bars", "--check") == (0, "", "") and run(repo, TOOL, "--bars") == (0, "", "")
    put(repo, "docs/i18n/fr/README.md", get(repo, page))  # French has a README only
    changed = "README.en.md\ndocs/i18n/vi/README.md\ndocs/i18n/de/README.md\ndocs/i18n/fr/README.md\n"
    assert run(repo, TOOL, "--bars", "--check") == (1, changed, "") and (repo / page).read_bytes() == before
    assert run(repo, TOOL, "--bars") == (0, changed, "") and run(repo, TOOL, "--bars") == (0, "", "")
    text = get(repo, page)
    assert "In 4 Sprachen" in text and "· [🇫🇷 Français](../fr/README.md)" + TAIL in text and "\n" not in text.replace("\r\n", "")
    assert "Français" not in get(repo, "QUICKSTART.en.md")


def test_H7_H10_H17_H40_language_declared_in_one_place():
    repo, row = fresh(), '    Lang("id", "Bahasa Indonesia", "id", "Tersedia dalam {n} bahasa"),\n'
    for kind in ("README", "QUICKSTART"):  # pages first, declaration forgotten: both pages, then README only
        put(repo, f"docs/i18n/pl/{kind}.md", get(repo, f"docs/i18n/de/{kind}.md"))
    undeclared = "docs/i18n/pl: language pl is not declared, add it to LANGS in tools/check_translations.py"
    red(repo, PAGES_GATE, undeclared)
    (repo / "docs/i18n/pl/QUICKSTART.md").unlink()
    assert "language vi" not in red(repo, PAGES_GATE, undeclared)
    swap(repo, TOOL, row, row + '    Lang("pl", "Polski", "pl", ""),\n')  # example 2: Polish, README only, no sentence yet
    put(repo, "docs/assets/flags/pl.svg", "<svg/>")
    assert run(repo, TOOL, "--bars")[0] == 0
    polish = get(repo, "docs/i18n/pl/README.md")
    assert "<strong>🌐 Available in 13 languages</strong>" in polish and "· 🇵🇱 **Polski** ·" in polish
    assert "[🇵🇱 Polski](docs/i18n/pl/README.md)" in get(repo, "README.en.md") and "Polski" not in get(repo, "QUICKSTART.en.md")
    assert "21 of 21 translations up to date" in run(repo, TOOL)[1]  # nobody went stale
    red(repo, PAGES_GATE, "docs/i18n/pl/QUICKSTART.md: missing, Polski needs both pages")


def test_H13_H14_H37_links_images_and_jumps():
    repo, page = fresh(), "docs/i18n/ko/README.md"
    swap(repo, page, "[jump]", "[a](nope.md) ![b](img/nope.png) <img src='nope.svg'> [c](../../../readme.en.md#start) "
         "[d](https://x.invalid/n.md) [e](mailto:a@b.c) [f](http://x.invalid) [g](../../../QUICKSTART.en.md#any) [jump]")
    err = red(repo, PAGES_GATE)
    assert [line.split(": ")[-1] for line in err.splitlines()] == ["nope.md", "img/nope.png", "../../../readme.en.md#start", "nope.svg"], err

    repo = fresh()
    put(repo, page, get(repo, page) + "\n### 설치\n\n### Notas\n\n### Notas\n\n### स्थापना की विधि\n\n### 安装 指南！\n\n### Cài đặt & chạy `--bars`\n\n"
        "[1](#설치) [2](#notas) [3](#notas-1) [4](#स्थापना-की-विधि) [5](#安装-指南) [6](#cài-đặt--chạy---bars)\n")
    assert run(repo, PAGES_GATE)[0] == 0, run(repo, PAGES_GATE)[2]
    put(repo, page, get(repo, page) + "[설치](#설치하기) [x](#notas-2)\n")  # example 3
    red(repo, PAGES_GATE, f"{page}:", "jump #설치하기 matches no heading", "jump #notas-2 matches no heading")


def test_H15_H16_H17_H18_both_ways_sections_dashes():
    repo = fresh()
    swap(repo, "docs/i18n/ja/QUICKSTART.md", "[English](../../../QUICKSTART.en.md)", "English")
    swap(repo, "QUICKSTART.en.md", "[Deutsch](docs/i18n/de/QUICKSTART.md)", "Deutsch")
    (repo / "docs/i18n/fr/QUICKSTART.md").unlink()  # the original now points at a language with no file
    put(repo, "docs/i18n/ru/README.md", get(repo, "docs/i18n/ru/README.md") + "\n## Extra\n")
    for number, dash in enumerate("\u2014\u2013\u2015", 1):
        put(repo, f"docs/i18n/zh/D{number}.md", f"ok - fine\na {dash} b\n")
    red(repo, PAGES_GATE, "docs/i18n/ja/QUICKSTART.md: no link back to QUICKSTART.en.md", "QUICKSTART.en.md: no link to docs/i18n/de/QUICKSTART.md",
        "dead link or image: docs/i18n/fr/QUICKSTART.md", "docs/i18n/fr/QUICKSTART.md: missing, Français needs both pages",
        "docs/i18n/ru/README.md: 2 major sections, README.en.md has 1", *(f"docs/i18n/zh/D{n}.md:2: long dash" for n in (1, 2, 3)))


def test_H20_H23_H35_pairs_found_without_a_list():
    repo = fresh()
    swap(repo, "docs/en/02-models.md", "(../02-mo-hinh.md)", "(../02-nhom.md)")  # right number, wrong twin
    put(repo, "docs/03-moi.md", "# Mới\n\n## S\n")  # a new chapter nobody declared
    put(repo, "DEPLOY.en.md", "# T\n\n## S\n\n[other](DEPLOY.md)\n")  # linked, but not at the top
    put(repo, "docs/ghi-chu.md", "# not a chapter\n")
    (repo / "docs/en/third-party-licenses.md").unlink()
    err = red(repo, DOCS_GATE, "docs/en/02-models.md: no link back to docs/02-mo-hinh.md at the top", "DEPLOY.en.md: no link to DEPLOY.md at the top",
              "docs/03-moi.md: no link at the top to its chapter 03", "docs/en/third-party-licenses.md: missing")
    assert "ghi-chu" not in err, err


def test_H21_H22_H36_links_language_and_counts():
    repo = fresh()
    put(repo, "docs/en/01-install.md", get(repo, "docs/en/01-install.md") + "[x](missing.md) \u2014\n")
    swap(repo, "README.md", "(README.en.md)", "(https://example.org)")
    swap(repo, "README.en.md", "says:", "Cài đặt nhanh, Hoàng Ngọc Vương says:")
    err = red(repo, DOCS_GATE, "docs/en/01-install.md:6: dead link or image: missing.md", "docs/en/01-install.md:6: long dash",
              "README.md: no link to README.en.md", "README.en.md:25: Vietnamese text: đặt")
    assert "Vương" not in err and "Việt" not in err, err
    repo = fresh()  # H22, example 6: the docs say 9, the app has 11
    swap(repo, "README.en.md", "11 providers", "9 providers")
    swap(repo, "docs/i18n/vi/README.md", "11 nhà cung cấp, **4 nhóm**", "9 nhà cung cấp, **5 nhóm**")
    swap(repo, "README.en.md", "**4 groups**", "four groups")
    red(repo, DOCS_GATE, "README.en.md: says 9 AI providers, the app has 11", "docs/i18n/vi/README.md: says 9 AI providers, the app has 11",
        "docs/i18n/vi/README.md: says 5 sidebar groups, the app has 4", "README.en.md: no number of sidebar groups found")
    put(repo, SEAM, get(HERE, SEAM))  # the seam as shipped, not yet filled in
    red(repo, DOCS_GATE, "cannot count the app's AI providers", "cannot count the app's sidebar groups")


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    tests, failed = [test for name, test in list(globals().items()) if name.startswith("test_")], 0
    for test in tests:
        try:
            test()
        except Exception as error:
            failed += 1
            print(f"FAIL {test.__name__}: {type(error).__name__}: {error}")
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"{len(tests) - failed} of {len(tests)} tests passed")
    sys.exit(1 if failed else 0)
