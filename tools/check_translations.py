#!/usr/bin/env python3
"""Watch the translated README and QUICKSTART pages.

  python tools/check_translations.py                 report each translation, always exits 0
  python tools/check_translations.py --github        same, plus GitHub notices and step summary
  python tools/check_translations.py --stamp FILE..  refresh the stamp on line 1 after a fix
  python tools/check_translations.py --bars          redraw language bars and flag rows
  python tools/check_translations.py --bars --check  list pages needing a redraw, write nothing
"""
import argparse
import hashlib
import os
import posixpath
import re
import sys
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

Lang = namedtuple("Lang", "code name flag sentence")

# The one place a language is declared, in the order every bar shows it.
# An empty sentence falls back to the first row's.
LANGS = [
    Lang("en", "English", "gb", "Available in {n} languages"),
    Lang("vi", "Tiếng Việt", "vn", "Có {n} thứ tiếng"),
    Lang("zh", "简体中文", "cn", "提供 {n} 种语言"),
    Lang("es", "Español", "es", "Disponible en {n} idiomas"),
    Lang("ja", "日本語", "jp", "{n} 言語で読めます"),
    Lang("hi", "हिन्दी", "in", "{n} भाषाओं में उपलब्ध"),
    Lang("pt-BR", "Português", "br", "Disponível em {n} idiomas"),
    Lang("ko", "한국어", "kr", "{n}개 언어로 제공"),
    Lang("ru", "Русский", "ru", "Доступно на {n} языках"),
    Lang("de", "Deutsch", "de", "In {n} Sprachen verfügbar"),
    Lang("fr", "Français", "fr", "Disponible en {n} langues"),
    Lang("id", "Bahasa Indonesia", "id", "Tersedia dalam {n} bahasa"),
]

README, QUICKSTART = "README.md", "QUICKSTART.md"
# Pages that do not live in docs/i18n/<code>/; data, so no code path compares a language code.
HOME = {README: {"en": "README.en.md"},
        QUICKSTART: {"en": "QUICKSTART.en.md", "vi": "QUICKSTART.md"}}
HANDWRITTEN = {"vi"}  # folders under docs/i18n whose pages carry no stamp
FLAG_IMAGE = "docs/assets/flags/{flag}.svg"

# How each kind of page draws its bar (contract: readers see these on 24 pages).
BAR = {
    README: {"own": "{emoji} **{name}**", "other": "[{emoji} {name}]({link})", "wrap": "{}"},
    QUICKSTART: {"own": "**{name}**", "other": "[{name}]({link})", "wrap": "*{}*"},
}
SEP = " · "
TAIL = SEP + "[🌍"  # the help-translate link after the README bar is the writer's, kept as is
FLAGS_START, FLAGS_END = "<!-- flags:start -->", "<!-- flags:end -->"
ROW_OPEN, ROW_CLOSE = '<p align="center">', "</p>"
ROW_SENTENCE = "<strong>🌐 {sentence}</strong><br><br>"
ROW_OWN = '<img src="{src}" alt="{name}" title="{name}" width="30">'
ROW_OTHER = '<a href="{link}" title="{name}"><img src="{src}" alt="{name}" width="30"></a>'

EMOJI, NAMES = "(?:[\U0001F1E6-\U0001F1FF]{2} )?", "|".join(re.escape(lang.name) for lang in LANGS)
BAR_ITEM = re.compile(rf"\[{EMOJI}(?:{NAMES})\]\(|\*\*(?:{NAMES})\*\*")
BAR_START = re.compile(rf"\*?{EMOJI}[\[*]*{EMOJI}(?:{NAMES})")
BAR_ITEMS_MIN = 2  # one language link among others is a writer's own line of links

HEX_MIN, HEX_MAX, DIGITS = 6, 64, 12
STAMP = re.compile(r"<!--\s*translated-from:\s*(.+?)\s*sha256:\s*([0-9a-fA-F]+)\s*-->")
STAMP_SOURCE = "<source file, from the repo root>"
STAMP_FORM = f"<!-- translated-from: {STAMP_SOURCE} sha256:<{HEX_MIN} to {HEX_MAX} hex digits> -->"
OK, STALE, NO_STAMP, GONE = "ok", "stale", "no-stamp", "source-missing"


def home(kind, code):
    """Repo-relative path of the README or QUICKSTART of one language."""
    return HOME[kind].get(code, f"docs/i18n/{code}/{kind}")


def rel(path):
    return path.relative_to(ROOT).as_posix()


def read(path, errors="strict"):
    # Bytes, not text mode: universal newlines would hide the file's own line endings.
    return path.read_bytes().decode("utf-8", errors)


def split_lines(text):
    """[content, ending] pairs, so a rewrite keeps every line's own ending."""
    return [list(pair) for pair in re.findall(r"([^\r\n]*)(\r\n|\r|\n|$)", text)][:-1]


def is_language_line(line):
    return "English" in line and "Tiếng Việt" in line and line.count(SEP) >= 2


def is_bar(line):
    """A bar the tool may redraw. The table row listing the languages is the writer's (H41)."""
    return bool(BAR_START.match(line)) and line.count(SEP) >= 2 \
        and len(BAR_ITEM.findall(line)) >= BAR_ITEMS_MIN and "|" not in line.split(TAIL)[0]


def fingerprint(text):
    """Contract H24: stamps already in the repo were computed exactly this way."""
    kept, in_flags, after_flags = [], False, False
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if in_flags:
            in_flags = FLAGS_END not in line
            after_flags = not in_flags
            continue
        blank_after_flags, after_flags = after_flags and not line.strip(), False
        if FLAGS_START in line:
            in_flags = True
        elif not blank_after_flags and not is_language_line(line):
            kept.append(line)
    return hashlib.sha256("\n".join(kept).encode("utf-8")).hexdigest()[:DIGITS]


def find_stamp(first_line):
    found = STAMP.search(first_line)
    return found if found and HEX_MIN <= len(found[2]) <= HEX_MAX else None


def source_of(stamp):
    """(path, problem): the source a stamp names, or why it cannot be used."""
    source = Path(os.path.normpath(ROOT / stamp[1]))
    if ROOT not in source.parents:
        return None, f"{stamp[1]} points outside the repository"
    if not source.is_file():
        return None, f"{stamp[1]} does not exist"
    return source, ""


def stamp_problem(page, original):
    """Why the stamp of a machine translation is unusable, for the gate (H39); stale is no problem (H4)."""
    lines = split_lines(read(ROOT / page))
    stamp = find_stamp(lines[0][0]) if lines else None
    source, problem = source_of(stamp) if stamp else (None, "missing or malformed")
    if source and rel(source) != original:
        problem = f"it names {stamp[1]}"
    return problem and f"{problem}; it must be {STAMP_FORM.replace(STAMP_SOURCE, original)}"


def undeclared():
    """Codes of folders holding a README or QUICKSTART that no bar leads to, for the gate (H40)."""
    found = {path.parent.name for kind in BAR for path in (ROOT / "docs/i18n").glob(f"*/{kind}")}
    return sorted(found - {lang.code for lang in LANGS})


def status(path):
    """(state, reason) of one translation; a bad file is named, never fatal."""
    try:
        lines = split_lines(read(path, "replace"))
        stamp = find_stamp(lines[0][0]) if lines else None
        if not stamp:
            return NO_STAMP, f"line 1 is not {STAMP_FORM}"
        source, problem = source_of(stamp)
        if problem:
            return GONE, problem
        now = fingerprint(read(source, "replace"))
    except OSError as error:
        return GONE, f"cannot read: {error}"
    # A stamp shorter than DIGITS can never equal a full fingerprint, so it reads as stale.
    if stamp[2][:DIGITS].lower() == now:
        return OK, ""
    return STALE, f"{stamp[1]} changed: stamped {stamp[2]}, now {now}"


def translations():
    base = ROOT / "docs" / "i18n"
    folders = [d for d in base.iterdir() if d.is_dir() and d.name not in HANDWRITTEN] \
        if base.is_dir() else []
    return sorted(rel(p) for d in folders for p in d.glob("*.md") if p.is_file())


def escape(text, extra=""):
    """GitHub reads % and line breaks (and , : in properties) as command syntax."""
    for char in "%\r\n" + extra:
        text = text.replace(char, f"%{ord(char):02X}")
    return text


def report(github):
    rows = [(path, *status(ROOT / path)) for path in translations()]
    behind = [row for row in rows if row[1] != OK]
    for path, state, why in rows:
        print(f"{state:<14} {path}" + (f"  ({why})" if why else ""))
    if github:
        for path, state, why in behind:
            print(f"::warning file={escape(path, ',:')},line=1::"
                  + escape(f"Translation {state}: {why}"))
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            lines = ["## Translations", ""]
            if behind:
                lines += [f"{len(behind)} of {len(rows)} translations need an update.", ""]
                lines += [f"- `{path}`: {state}, {why}" for path, state, why in behind]
            else:
                lines.append(f"All {len(rows)} translations are up to date.")
            with open(summary, "a", encoding="utf-8", newline="\n") as out:
                out.write("\n".join(lines) + "\n")
    print(f"{len(rows) - len(behind)} of {len(rows)} translations up to date")
    return 0  # H4: a stale translation is a reminder, never a failure


def stamp_files(names):
    refused = 0
    for name in names:
        shown = Path(name).as_posix()
        try:
            # surrogateescape: bytes that are not UTF-8 survive the round trip untouched.
            text = Path(name).read_bytes().decode("utf-8", "surrogateescape")
            first = re.match(r"[^\r\n]*", text)[0]
            stamp = find_stamp(first)
            source, problem = source_of(stamp) if stamp else (None, "")
            if not stamp:
                problem = (f"no stamp on line 1, nothing changed. Add this as the first "
                           f"line, then run --stamp again: {STAMP_FORM}")
            if not problem:
                new = first[:stamp.start(2)] + fingerprint(read(source, "replace")) \
                    + first[stamp.end(2):]
                if new != first:
                    Path(name).write_bytes(
                        (new + text[len(first):]).encode("utf-8", "surrogateescape"))
                print(f"stamped {shown}")
        except OSError as error:
            problem = f"cannot read or write: {error}"
        if problem:
            refused += 1
            print(f"{shown}: {problem}", file=sys.stderr)
    return 1 if refused else 0


def link(page, target):
    return posixpath.relpath(target, posixpath.dirname(page) or ".")


def text_bar(kind, page, here, present, old):
    style, items = BAR[kind], []
    for lang in present:
        emoji = "".join(chr(0x1F1E6 + ord(c) - ord("a")) for c in lang.flag)
        items.append(style["own" if lang is here else "other"].format(
            emoji=emoji, name=lang.name, link=link(page, home(kind, lang.code))))
    tail = old[old.index(TAIL):] if TAIL in old else ""
    return style["wrap"].format(SEP.join(items)) + tail


def flag_row(page, here, present):
    sentence = (here.sentence or LANGS[0].sentence).format(n=len(present))
    row = [FLAGS_START, ROW_OPEN, ROW_SENTENCE.format(sentence=sentence)]
    for lang in present:
        row.append((ROW_OWN if lang is here else ROW_OTHER).format(
            src=link(page, FLAG_IMAGE.format(flag=lang.flag)), name=lang.name,
            link=link(page, home(README, lang.code))))
    return row + [ROW_CLOSE, FLAGS_END]


def redraw(kind, page, here, present, text):
    """(page with its bar and flag row redrawn, problem); a page with a problem stays as it is."""
    lines = split_lines(text)
    bar = next((i for i, (line, _) in enumerate(lines) if is_bar(line)), None)
    if bar is None:
        return text, (f"no language bar found, page left alone. Put one back by hand "
                      f"([English](...){SEP}[Tiếng Việt](...){SEP}...), then redraw it")
    if kind == README:
        marks = [i for i, (line, _) in enumerate(lines) if line.strip() in (FLAGS_START, FLAGS_END)]
        paired = len(marks) == 2 and lines[marks[0]][0].strip() == FLAGS_START \
            and lines[marks[1]][0].strip() == FLAGS_END and not marks[0] < bar < marks[1]
        if marks and not paired:
            return text, (f"flag markers are not one {FLAGS_START} followed by one {FLAGS_END} "
                          f"above the bar, page left alone. Fix them by hand, then redraw")
        row = [*flag_row(page, here, present), ""]
        # A row that is already right keeps its own line endings, even in a file that mixes them.
        if [line for line, _ in lines[max(0, bar - len(row)):bar]] != row:
            ending = lines[0][1] or "\n"
            if marks:
                after = marks[1] + 1
                while after < len(lines) and not lines[after][0].strip():
                    after += 1
                del lines[marks[0]:after]
                bar -= after - marks[0] if marks[0] < bar else 0
            lines[bar:bar] = [[part, ending] for part in row]
            bar += len(row)
    lines[bar][0] = text_bar(kind, page, here, present, lines[bar][0])
    return "".join(content + end for content, end in lines), ""


def plan():
    """(page, text now, text redrawn, problem) of every page; the gate asks this too (H38)."""
    for kind in BAR:
        present = [lang for lang in LANGS if (ROOT / home(kind, lang.code)).is_file()]
        for here in present:
            page = home(kind, here.code)
            old = read(ROOT / page)
            yield (page, old, *redraw(kind, page, here, present, old))


def bars(check):
    pending = 0
    for page, old, new, problem in plan():
        if problem:
            print(f"{page}: {problem}", file=sys.stderr)
        elif new != old:
            pending += 1
            if not check:
                (ROOT / page).write_bytes(new.encode("utf-8"))
            print(page)
    return 1 if check and pending else 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        # A Windows console that cannot show Korean or Hindi must not kill the command.
        stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--github", action="store_true", help="add GitHub notices and summary")
    parser.add_argument("--stamp", nargs="+", metavar="FILE", help="refresh the stamp of FILE")
    parser.add_argument("--bars", action="store_true", help="redraw language bars and flag rows")
    parser.add_argument("--check", action="store_true", help="with --bars: only list, write nothing")
    args = parser.parse_args(argv)
    if args.stamp:
        return stamp_files(args.stamp)
    if args.bars:
        return bars(args.check)
    return report(args.github)


if __name__ == "__main__":
    sys.exit(main())
