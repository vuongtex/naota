"""Read the owner's sample pictures, and only those: the caller is a model that may have been tricked."""
import base64
import os
from urllib.parse import unquote

from said_error import SaidError
from vault_paths import is_inside

MAX_IMAGES = 4
MAX_BYTES = 12 * 1024 * 1024
NAME_CHARS = 260  # the longest path of a stock Windows; a model may send a whole picture as a "path"
EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def sniff_mime(data):
    """The picture type its first bytes show, whatever the file is called; '' when it is no picture."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return ""


def split_paths(value, vault_root):
    """A list, or text with commas or line breaks, as clean paths. A real file name may hold a comma."""
    if isinstance(value, str):
        if "," in value and os.path.isfile(os.path.join(vault_root, _bare(value))):
            value = [value]
        else:
            value = value.strip()
            if value.startswith("[") and value.endswith("]"):  # a JSON list sent as text
                value = value[1:-1]
            value = value.replace("\n", ",").split(",")
    if not isinstance(value, (list, tuple)):
        return []
    return [path for path in (_bare(v) for v in value if isinstance(v, str)) if path]


def check_count(paths):
    if len(paths) > MAX_IMAGES:
        raise SaidError(f"Đang gửi {len(paths)} ảnh mẫu, tối đa là {MAX_IMAGES} ảnh.",
                        f"You are sending {len(paths)} sample images; the limit is {MAX_IMAGES}.")


def read_image(path, vault_root, allow=None):
    """{'name', 'mime', 'data'} of one picture, original bytes. Raises SaidError naming the picture.

    allow(real_path) may let one path from outside the brain through; if it fails, the answer is no.
    """
    path = _bare(path)
    real = _find(path, vault_root)
    if not real or not (is_inside(real, vault_root) or _allowed(allow, real)):
        raise _bad(path, "chỉ dùng được ảnh nằm trong bộ não", "only pictures inside the brain can be used")
    if not real.lower().endswith(EXTENSIONS):
        raise _bad(path, "chỉ nhận png, jpg, jpeg, webp, gif", "only png, jpg, jpeg, webp and gif are accepted")
    if not os.path.isfile(real):
        raise _bad(path, "không tìm thấy file", "the file was not found")
    try:
        size = os.path.getsize(real)
        if size > MAX_BYTES:
            heavy = f"{size / 1024 / 1024:.1f} MB"
            raise _bad(path, f"nặng {heavy}, giới hạn là 12 MB", f"it is {heavy}, the limit is 12 MB")
        with open(real, "rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as err:
        raise _bad(path, "không mở được file", "the file cannot be opened") from err
    if not data:
        raise _bad(path, "file rỗng, 0 byte", "the file is empty, 0 bytes")
    mime = sniff_mime(data)
    if not mime:
        raise _bad(path, "nội dung không phải ảnh", "its content is not a picture")
    return {"name": os.path.basename(real), "mime": mime, "data": data}


def data_url(image):
    return f"data:{image['mime']};base64,{base64.b64encode(image['data']).decode('ascii')}"


def _bare(path):
    return str(path).strip().strip("\"'`<>").strip()


def _find(path, vault_root):
    """The real path meant. An embed line of ours carries %20 for a space, so that form works too."""
    if not path or not vault_root or "\0" in path:
        return ""
    tries = [path, unquote(path)]
    if os.sep == "/":
        tries.append(path.replace("\\", "/"))
    full = [os.path.realpath(os.path.join(vault_root, p)) for p in tries]
    return next((p for p in full if os.path.exists(p)), full[0])


def _allowed(allow, real):
    try:
        return bool(allow and allow(real))
    except Exception:
        return False


def _bad(path, vi, en):
    return SaidError(f"Ảnh mẫu \"{path[:NAME_CHARS]}\": {vi}.", f"Sample image \"{path[:NAME_CHARS]}\": {en}.")
