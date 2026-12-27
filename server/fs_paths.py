"""Paths and small file operations shared by the file tools and by undo.

Every path is judged by its real place, after all links, and the reading or writing
that follows uses that same real place.
"""
import errno
import os
import re
import secrets
import stat
import sys
import time
import unicodedata

WINDOWS = os.name == "nt"
_MAC = sys.platform == "darwin"
NO_WINDOW = {"creationflags": 0x08000000} if WINDOWS else {}    # CREATE_NO_WINDOW
LONG = 237      # Windows stops at 259; a temporary file beside this one may have a name 22 characters longer
_WAITS = (0.005, 0.01, 0.02, 0.04, 0.08, 0.16, 0.32)   # seconds between tries to swap a file in
TEMP_PREFIX = ".naota-tmp-"
# Names old Windows gave to devices. Files and folders may still carry them; the long-path prefix tells the two apart.
_DEVICE = re.compile(r"(?i)[\\/](?:con|prn|aux|nul|com[0-9\u00b9\u00b2\u00b3]|lpt[0-9\u00b9\u00b2\u00b3]|conin\$|conout\$)"
                     r"\s*(?:\.[^\\/]*)?(?=[\\/]|$)")
_LINK_TAGS = (0xA000000C, 0xA0000003)   # symbolic link, junction


class Changed(Exception):
    """The file is no longer what the caller checked."""


def key(path):
    """A form in which two names of the same file compare equal on this system."""
    if WINDOWS:
        return os.path.normcase(path)
    return unicodedata.normalize("NFC", path).casefold() if _MAC else path


def inside(path, root):
    p, r = key(path), key(root)
    return p == r or p.startswith(r.rstrip(os.sep) + os.sep)


def long_path(path):
    """Windows needs a prefix for long paths, and to find a file called `aux` instead of a device."""
    if WINDOWS and not path.startswith("\\\\?\\") and (len(path) > LONG or _DEVICE.search(path)):
        path = os.path.normpath(os.path.join(os.getcwd(), path))    # abspath() would turn `x\nul` into the device
        return "\\\\?\\UNC" + path[1:] if path.startswith("\\\\") else "\\\\?\\" + path
    return path


def is_link(path, st=None):
    """Symbolic link or Windows junction (cloud placeholders are ordinary files)."""
    try:
        st = st or os.lstat(long_path(path))
        if stat.S_ISLNK(st.st_mode):
            return True
        if WINDOWS and st.st_file_attributes & 0x400:
            tag = getattr(st, "st_reparse_tag", 0) or os.lstat(long_path(path)).st_reparse_tag
            return tag in _LINK_TAGS
    except OSError:
        pass
    return False


def unusable(path):
    """True for text no file on this system can be named by."""
    if "\0" in path or not path:
        return True
    if not WINDOWS:
        return False
    drive, rest = os.path.splitdrive(path)
    if ":" in rest or (drive.endswith(":") and rest[:1] not in ("\\", "/")):
        return True
    return any(p not in ("", ".", "..") and p != p.rstrip(" .") for p in re.split(r"[\\/]", rest))


def names_device(path):
    """Does a step of this full path name a device, with no file or folder of that name on the disk?"""
    flat = os.path.normpath(path)
    return WINDOWS and any(not os.path.lexists(long_path(flat[:m.end()])) for m in _DEVICE.finditer(flat))


def real_name(folder, name):
    """How `name` is really written in `folder` on a system that ignores case, else `name`."""
    if not (WINDOWS or _MAC):
        return name
    try:
        names = os.listdir(long_path(folder))
    except OSError:
        return name
    return name if name in names else next((n for n in names if key(n) == key(name)), name)


def real_path(path):
    """The place after all links, without the long-path prefix."""
    real = os.path.realpath(long_path(path) if WINDOWS and _DEVICE.search(path) else path)
    if real.startswith("\\\\?\\") and WINDOWS:
        real = "\\" + real[7:] if real[4:8].upper() == "UNC\\" else real[4:]
    if _MAC:        # macOS keeps the case the caller typed; guards must see the real one
        parts, at = real.split(os.sep), os.sep
        for part in parts[1:]:
            at = os.path.join(at, real_name(at, part))
        real = at
    return real


class Refused(Exception):
    """`why` is one of: bad, outside, missing."""

    def __init__(self, why):
        super().__init__(why)
        self.why = why


class Spot:
    """A judged path: `real` place, the place as `typed`, its `area` (brain, work, upload, outside)."""

    def __init__(self, real, typed, area):
        self.real, self.typed, self.area = real, typed, area
        self.pinned = False     # reached through a workspace, not through the brain


class Places:
    """The folders one turn may use."""

    def __init__(self, brain, workspaces=(), uploads=None):
        self.brain = real_path(brain)
        self.work = []
        for folder in workspaces or ():
            real = real_path(folder)
            if os.path.isdir(long_path(real)) and all(key(real) != key(w) for w in self.work):
                self.work.append(real)
        self.roots = [self.brain] + self.work
        self.uploads = real_path(uploads) if uploads else None
        self._typed = self.roots + [os.path.abspath(p) for p in [brain, *(workspaces or ())] + ([uploads] if uploads else [])]

    def area(self, real):
        return "brain" if inside(real, self.brain) else "work" if any(inside(real, w) for w in self.work) else "outside"

    def _spot(self, path):
        """Judge one full path, or None when it must not even be looked at, or names a device."""
        if path.startswith(("\\\\", "//")) and WINDOWS:
            flat = os.path.normpath(path)
            if not any(inside(flat, r) for r in self._typed):
                return None     # asking a far machine can hang
        try:
            if names_device(path):
                return None
            real = real_path(path)
        except (OSError, ValueError):
            return None
        return Spot(real, os.path.normpath(path), self.area(real))

    def _candidates(self, path):
        if unusable(path):
            raise Refused("bad")
        if os.path.isabs(path) or path[:1] in ("/", os.sep):
            spots = [self._spot(os.path.join(self.brain, path))]
        else:
            spots = [self._spot(os.path.join(root, path)) for root in self.roots]
            for spot in spots[1:]:
                if spot:
                    spot.pinned = True
        return [s for s in spots if s]

    def find(self, path, folder=False, uploads=False):
        """The existing file (or folder) meant by `path`; the brain wins, then workspaces in order."""
        spots = self._candidates(path)
        good = [s for s in spots if s.area != "outside"]
        first, second = (os.path.isdir, os.path.exists) if folder else (os.path.isfile, os.path.exists)
        for test in (first, second):
            for s in good:
                if test(long_path(s.real)):
                    return s
        got = self._upload(path) if uploads and self.uploads else None
        if got:
            return got
        raise Refused("missing" if good else "outside" if spots or not (WINDOWS and _DEVICE.search("/" + path)) else "bad")

    def _upload(self, path):
        if os.path.isabs(path):
            spot = self._spot(path)
        elif re.search(r"[\\/]", path) or path in (".", ".."):
            return None
        else:
            spot = self._spot(os.path.join(self.uploads, path))
        if spot and inside(spot.real, self.uploads) and os.path.isfile(long_path(spot.real)):
            spot.area = "upload"
            return spot
        return None

    def _under_known_folder(self, spots, path):
        """New folders inside `src/` go to the workspace that has `src/`, unless the brain has one too."""
        first = next((p for p in re.split(r"[\\/]", path) if p not in ("", ".")), "")
        if first in ("", "..") or os.path.isdir(long_path(os.path.join(self.brain, first))):
            return None
        return next((s for s in spots if s.pinned and s.area == "work"
                     and any(inside(s.real, w) and os.path.isdir(long_path(os.path.join(w, first))) for w in self.work)), None)

    def for_write(self, path, outside=False):
        """Where writing `path` lands: an existing file as in find(), else next to an existing parent folder,
        else in the workspace that already has the first folder of `path`, else in the brain."""
        try:
            return self.find(path)
        except Refused as e:
            if e.why == "bad" or (e.why == "outside" and not outside):
                raise
        spots = self._candidates(path)
        at = next((s for s in spots if s.pinned and os.path.isdir(long_path(os.path.dirname(s.real)))), None) \
            or self._under_known_folder(spots, path) or (spots[0] if spots else None)
        # A link that leads out is refused here, not silently replaced by a folder of the same name elsewhere.
        if not at or (at.area == "outside" and (not outside or (self.uploads and inside(at.real, self.uploads)))):
            raise Refused("outside")
        return at

    def show(self, real):
        """The shortest path that find() would take back to this same file."""
        for root in self.roots:
            if inside(real, root) and key(real) != key(root):
                rel = real[len(root.rstrip(os.sep)) + 1:]
                try:
                    if key(self.find(rel).real) == key(real):
                        return slashes(rel)
                except Refused:
                    pass
        return slashes(real)

    def relatives(self, spot):
        """Every way a guard may know this file: relative to each root, by real place and as typed."""
        out = []
        for path in {spot.real, spot.typed}:
            out += [slashes(path[len(r.rstrip(os.sep)) + 1:] or "." if WINDOWS else os.path.relpath(path, r)) for r in {*self.roots, *self._typed} if inside(path, r)]
        return out


def slashes(path):
    return path.replace("\\", "/") if WINDOWS else path


def read_bytes(path, cap=None):
    """Content of an ordinary file; a pipe or device would block for ever, so it is an error."""
    path = long_path(path)
    st = os.stat(path)
    if not stat.S_ISREG(st.st_mode):
        raise OSError(errno.EINVAL, "not a regular file")
    with open(path, "rb") as f:
        return f.read() if cap is None else f.read(cap)


def write_replacing(path, data, expect=None):
    """Swap in new content in one step, keeping the file's mode.

    `expect(bytes or None)` is asked just before the swap with what is there now
    (None when there is no file); False raises Changed and leaves everything alone.
    """
    path = long_path(path)
    temp = os.path.join(os.path.dirname(path), TEMP_PREFIX + secrets.token_hex(6))
    old = os.stat(path) if os.path.exists(path) else None
    if old and not os.access(path, os.W_OK):
        raise PermissionError(errno.EACCES, "read-only file")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o666)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if old:
            if not WINDOWS and (old.st_uid, old.st_gid) != (os.getuid(), os.getgid()):
                try:
                    os.chown(temp, old.st_uid, old.st_gid)
                except OSError:
                    pass
            os.chmod(temp, stat.S_IMODE(old.st_mode))
        for wait in (*_WAITS, None):     # a virus scanner holds a new file for a moment
            if expect and not expect(read_bytes(path) if os.path.exists(path) else None):
                raise Changed()
            try:
                os.replace(temp, path)
                return
            except PermissionError:
                if wait is None or not WINDOWS:
                    raise
                time.sleep(wait)
    finally:
        if os.path.lexists(temp):
            os.chmod(temp, 0o600)
            os.unlink(temp)


def disk_reason(e, pick):
    """Plain words for a disk error, without the system's own text."""
    code = getattr(e, "errno", None)
    if code in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
        return pick("ổ đĩa đã đầy", "the disk is full")
    if code in (errno.ENOENT, errno.ENOTDIR):
        return pick("file hoặc thư mục không còn ở đó", "the file or folder is no longer there")
    if code in (errno.EACCES, errno.EPERM, errno.EROFS, errno.EBUSY):
        return pick("file đang bị chương trình khác giữ, hoặc không có quyền trên file này",
                    "another program holds the file, or there is no permission for it")
    if code == errno.ENAMETOOLONG or (WINDOWS and code == errno.EINVAL):
        return pick("tên file không hợp lệ hoặc quá dài", "the file name is not valid or too long")
    return pick("ổ đĩa báo lỗi %s", "the disk reported error %s") % (code or type(e).__name__)
