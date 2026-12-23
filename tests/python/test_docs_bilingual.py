"""Gate, H20 to H23: Vietnamese and English docs stay paired. Run it with python; exit 1 lists the errors."""
import re
import sys

sys.dont_write_bytecode = True  # a gate writes nothing, not even a cache
import app_counts
import test_translated_pages as pages
from test_translated_pages import ROOT

VI_README, EN_README, SHORT_README = "docs/i18n/vi/README.md", "README.en.md", "README.md"
PAIRS = [
    (VI_README, EN_README), ("QUICKSTART.md", "QUICKSTART.en.md"), ("DEPLOY.md", "DEPLOY.en.md"),
    ("docs/i18n/vi/CONTRIBUTING.md", "CONTRIBUTING.md"), ("docs/README.md", "docs/en/README.md"),
    ("docs/giay-phep-ben-thu-ba.md", "docs/en/third-party-licenses.md"),
]
CHAPTER = re.compile(r"(\d+)-")
# Letters only Vietnamese uses; accents shared with French or Portuguese are left out.
VIETNAMESE = re.compile("[ăđơưĂĐƠƯ\u1ea0-\u1ef9]")
# What the docs must say the app has: (what, who knows, phrase per page).
COUNTS = [
    ("AI providers", app_counts.ai_provider_count,
     {VI_README: r"(\d+) nhà cung cấp", EN_README: r"(\d+) providers"}),
    ("sidebar groups", app_counts.sidebar_group_count,
     {VI_README: r"\*\*(\d+) nhóm\*\*", EN_README: r"\*\*(\d+) groups\*\*"}),
]


def top_targets(page):
    """Files linked before the first major section: 'at the top of the page'."""
    lines = pages.prose(pages.read(page))
    levels = [len(found[1]) if found else 0 for found in map(pages.HEADING.match, lines)]
    return pages.targets(page, lines[:(levels + [pages.MAJOR]).index(pages.MAJOR)])


def chapters(folder):
    """{path: number}; found on disk, so a new chapter is checked without being declared (H23)."""
    files = sorted(p.name for p in (ROOT / folder).glob("*.md") if CHAPTER.match(p.name))
    return {f"{folder}/{name}": CHAPTER.match(name)[1] for name in files}


def pair_errors():
    errors, sides = [], (chapters("docs"), chapters("docs/en"))
    for a, b in PAIRS:
        for page, other in ((a, b), (b, a)):
            if not pages.exists(page):
                errors.append(f"{page}: missing, it is the pair of {other}")
            elif pages.exists(other) and other not in top_targets(page):
                errors.append(f"{page}: no link to {other} at the top")
    for mine, theirs in (sides, sides[::-1]):
        for page, number in mine.items():
            twins = [t for t in top_targets(page) if theirs.get(t) == number]
            if not twins:
                errors.append(f"{page}: no link at the top to its chapter {number} in the other language")
            errors += [f"{twin}: no link back to {page} at the top"
                       for twin in twins if page not in top_targets(twin)]
    return errors, [*sides[0], *sides[1]]


def count_errors():
    errors = []
    for what, ask, phrases in COUNTS:
        try:
            real = ask(ROOT)
        except Exception as error:  # the app changed shape: say so, never skip
            real = repr(error)
        if type(real) is not int:
            errors.append(f"cannot count the app's {what} (app_counts.py gave {real!r})")
            continue
        for page, phrase in phrases.items():
            said = re.findall(phrase, pages.read(page)) if pages.exists(page) else []
            if not said:
                errors.append(f"{page}: no number of {what} found (looked for {phrase})")
            errors += [f"{page}: says {n} {what}, the app has {real}"
                       for n in said if int(n) != real]
    return errors


def check():
    errors, guide = pair_errors()
    files = {SHORT_README, *guide, *(page for pair in PAIRS for page in pair)}
    for page in sorted(filter(pages.exists, files)):
        errors += pages.page_errors(page)
    if pages.exists(SHORT_README):
        errors += [f"{SHORT_README}: no link to {full}" for full in (VI_README, EN_README)
                   if full not in pages.targets(SHORT_README)]
    if pages.exists(EN_README):
        for number, line in enumerate(pages.read(EN_README).splitlines(), 1):
            # Proper names are capitalised, so only lower-case words count as a sentence.
            words = [w for w in re.findall(r"[^\W\d_]+", line)
                     if VIETNAMESE.search(w) and not w[0].isupper()]
            if words:
                errors.append(f"{EN_README}:{number}: Vietnamese text: {' '.join(words)}")
    return errors + count_errors()


if __name__ == "__main__":
    pages.finish(check())
