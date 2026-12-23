"""Note names and wiki links: pure text helpers, standard library only.

Every place that compares note names goes through name_key(), so a name typed
with composed accents and a file name stored with decomposed accents meet.
"""
import re
import unicodedata

NOTE_SUFFIX = ".md"

_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")
# A code span opens and closes with backtick runs of the same length.
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.S)
_WIKI_LINK = re.compile(r"\[\[([^\[\]\r\n]+)\]\]")
# A leading number is an ordinal only when a separator follows it and the
# rest does not start with a digit ("2024-12" is a date, not "item 2024").
_ORDINAL = re.compile(r"\d+\s*[-_.)]\s*(?=[^\d\s])(.+)$")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def name_key(name: str) -> str:
    """Comparison form of a note name: composed accents, lower case."""
    # Lower-casing can decompose a few letters, hence the second pass.
    return nfc(nfc(name).lower())


def is_note_file(filename: str) -> bool:
    return len(filename) > len(NOTE_SUFFIX) and filename[-len(NOTE_SUFFIX):].lower() == NOTE_SUFFIX


def note_stem(filename: str) -> str:
    return filename[:-len(NOTE_SUFFIX)] if is_note_file(filename) else filename


def folder_label(name: str) -> str:
    """Display name of a folder: "04 - Tech" shows as "Tech", "2024 Bills" stays."""
    text = nfc(name).strip()
    found = _ORDINAL.match(text)
    return found.group(1).strip() if found else text


def _prose(text: str) -> str:
    """The text with fenced code blocks and inline code spans removed."""
    paragraphs: list[str] = []
    current: list[str] = []
    fence = ""
    for line in text.splitlines():
        mark = _FENCE.match(line)
        if fence:
            if mark and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence) \
                    and not mark.group(2).strip():
                fence = ""
            continue
        # A backtick fence cannot carry backticks in its info string; that is inline code.
        if mark and not (mark.group(1)[0] == "`" and "`" in mark.group(2)):
            fence = mark.group(1)
            line = ""
        if line.strip():
            current.append(line)
        elif current:
            paragraphs.append("\n".join(current))
            current = []
    if current:
        paragraphs.append("\n".join(current))
    # Spans are matched per paragraph so one stray backtick cannot swallow the note.
    return "\n\n".join(_CODE_SPAN.sub(" ", part) for part in paragraphs)


def link_name(raw: str) -> str:
    """Name a [[...]] body points at: no alias, no heading, no folder, no suffix."""
    name = raw.split("|", 1)[0].rstrip("\\")  # tables escape the pipe as \|
    name = name.split("#", 1)[0].replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name_key(note_stem(name))


def extract_link_targets(text: object) -> list[str]:
    """Names a piece of text links to, each once, in order of first appearance.

    Never raises: callers run this over every note, readable or not.
    """
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("utf-8", "replace")
    if not isinstance(text, str) or "[[" not in text:
        return []
    found: dict[str, None] = {}
    for hit in _WIKI_LINK.finditer(_prose(text)):
        name = link_name(hit.group(1))
        if name:
            found[name] = None
    return list(found)
