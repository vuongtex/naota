"""One spelling for every way to write the same brain folder."""
import os
import unicodedata


def canonical_brain(path):
    """K-13. Links, case on Windows, trailing separators and Unicode form do not matter."""
    if not path:
        return ""
    full = os.path.normcase(os.path.realpath(os.path.expanduser(os.fspath(path))))
    return unicodedata.normalize("NFC", full).rstrip("\\/") or full
