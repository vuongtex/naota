"""Gate, H13 to H19 and H38 to H40: translated pages are not broken. Run it with python; exit 1 lists the errors."""
import functools, os, posixpath, re, sys, unicodedata
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True  # a gate writes nothing, not even a cache
sys.path.insert(0, str(ROOT / "tools"))
import check_translations as tool  # the language table lives there only

LONG_DASHES = "\u2014\u2013\u2015"
EXTERNAL = ("http://", "https://", "mailto:")
MD_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)")
HTML_LINK = re.compile(r"""\b(?:href|src)\s*=\s*["']([^"']+)["']""")
HTML_ANCHOR = re.compile(r"""<[^>]*\b(?:id|name)\s*=\s*["']([^"']+)["']""")
HEADING = re.compile(r"\s*(#+)\s+(.*?)\s*#*\s*$")
MAJOR = 2  # the level-1 heading is the page title, so major sections are the next level


def read(page):
    return (ROOT / page).read_text(encoding="utf-8")


def prose(text):
    """Lines with fenced code blanked: samples are neither links nor headings (H16, H19)."""
    lines, fence = [], ""
    for line in text.splitlines():
        mark = re.match(r"\s*(```|~~~)", line)
        code = bool(fence or mark)
        if mark and fence in ("", mark[1]):
            fence = "" if fence else mark[1]
        lines.append("" if code else line)
    return lines


def slug(title):
    """GitHub's anchor for a heading. Combining marks are kept: Python's \\w drops Hindi vowel signs."""
    title = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", "", title)
    title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
    kept = (c for c in title.lower() if c in "- " or unicodedata.category(c)[0] in "LM"
            or unicodedata.category(c) in ("Nd", "Nl", "Pc"))
    return "".join(kept).replace(" ", "-")


def headings(lines, level=None):
    found = (HEADING.match(line) for line in lines)
    return [h[2] for h in found if h and level in (None, len(h[1]))]


def anchors(lines):
    seen, names = {}, set(HTML_ANCHOR.findall("\n".join(lines)))
    for title in headings(lines):
        base = slug(title)
        seen[base] = seen.get(base, -1) + 1
        names.add(f"{base}-{seen[base]}" if seen[base] else base)
    return names


def links(lines):
    """(line number, target) of every local link and image, Markdown or HTML (H37)."""
    for number, line in enumerate(lines, 1):
        line = re.sub(r"(`+).*?\1", "", line)
        for target in MD_LINK.findall(line) + HTML_LINK.findall(line):
            if not target.startswith(EXTERNAL):
                yield number, target


def resolve(page, target):
    """Repo-relative file a link points at; '' for a jump inside the page."""
    path = unquote(target.split("#")[0].split("?")[0])
    if not path:
        return ""
    folder = "" if path.startswith("/") else posixpath.dirname(page)
    return posixpath.normpath(posixpath.join(folder, path.lstrip("/")))


@functools.lru_cache(maxsize=None)
def names_in(folder):
    return frozenset(os.listdir(folder)) if os.path.isdir(folder) else frozenset()


def exists(path):
    """Case-exact like GitHub: Windows and macOS would forgive a wrong capital."""
    folder = str(ROOT)
    for part in path.split("/"):
        if part not in names_in(folder):
            return False
        folder = os.path.join(folder, part)
    return True


def targets(page, lines=None):
    lines = prose(read(page)) if lines is None else lines
    return {resolve(page, target) for _, target in links(lines)}


def page_errors(page):
    """Dead links and images (H13), dead jumps (H14), long dashes (H18) of one page."""
    text, errors = read(page), []
    lines = prose(text)
    here = anchors(lines)
    for number, target in links(lines):
        file, jump = resolve(page, target), unquote(target.partition("#")[2])
        if file and not exists(file):
            errors.append(f"{page}:{number}: dead link or image: {target}")
        elif not file and jump and jump not in here:
            errors.append(f"{page}:{number}: jump {target} matches no heading of this page")
    for number, line in enumerate(text.splitlines(), 1):
        if any(dash in line for dash in LONG_DASHES):
            errors.append(f"{page}:{number}: long dash (U+2014, U+2013 or U+2015)")
    return errors


def bar_errors():
    """Language bars and flag rows that differ from what --bars would draw (H38)."""
    redraw = "python tools/check_translations.py --bars"
    return [f"{page}: {problem}: {redraw}" if problem else
            f"{page}: language bar or flag row out of date, redraw it: {redraw}"
            for page, old, new, problem in tool.plan() if problem or new != old]


def check():
    errors, pages = bar_errors(), set()
    errors += [f"docs/i18n/{code}: language {code} is not declared, add it to LANGS in tools/check_translations.py"
               for code in tool.undeclared()]
    for kind in tool.BAR:
        original = tool.home(kind, tool.LANGS[0].code)
        for lang in tool.LANGS:
            page = tool.home(kind, lang.code)
            if not exists(page):
                errors.append(f"{page}: missing, {lang.name} needs both pages")
                continue
            pages.add(page)
            if page != original and lang.code not in tool.HANDWRITTEN:
                problem = tool.stamp_problem(page, original)
                errors += [f"{page}: bad stamp on line 1: {problem}"] if problem else []
            if page == original or not exists(original):
                continue
            if original not in targets(page):
                errors.append(f"{page}: no link back to {original}")
            if page not in targets(original):
                errors.append(f"{original}: no link to {page}")
            mine, theirs = (len(headings(prose(read(p)), MAJOR)) for p in (page, original))
            if mine != theirs:
                errors.append(f"{page}: {mine} major sections, {original} has {theirs}")
    pages.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "docs/i18n").glob("*/*.md"))
    return errors + [error for page in sorted(pages) for error in page_errors(page)]


def finish(errors):
    sys.stderr.reconfigure(errors="backslashreplace")  # a Hindi file name must not kill the gate
    print("\n".join(errors) if errors else "ok", file=sys.stderr if errors else sys.stdout)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    finish(check())
