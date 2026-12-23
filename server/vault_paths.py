"""Where things are inside a brain folder: containment, and the attachments folder."""
import os
import re

# "attachments" in any case, maybe behind an order number: "05 - Attachments", "3_attachments".
_ATTACHMENTS = re.compile(r"(?:\d+\s*[-_.]\s*)?attachments", re.IGNORECASE)


def is_inside(path, root):
    """True when path, after following every link, is root itself or lies under it."""
    real, base = (os.path.normcase(os.path.realpath(p)) for p in (path, root))
    try:
        return os.path.commonpath([real, base]) == base
    except ValueError:  # different drives on Windows
        return False


def is_attachments_name(name):
    return bool(_ATTACHMENTS.fullmatch(name.strip()))


def attachments_dir(brain_dir, create=True):
    """The brain's attachments folder, reusing the owner's spelling. '' if absent and not created."""
    with os.scandir(brain_dir) as entries:
        found = [e.name for e in entries if is_attachments_name(e.name) and e.is_dir()]
    if found:
        return os.path.join(brain_dir, min(found, key=lambda n: (n != "attachments", n)))
    if not create:
        return ""
    path = os.path.join(brain_dir, "attachments")
    os.makedirs(path, exist_ok=True)
    return path
