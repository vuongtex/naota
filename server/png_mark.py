"""Mark a PNG as made by AI (Vietnamese law 134/2025, articles 7 and 11), without touching the picture.

An image that carries a signed C2PA manifest is left byte for byte as it is: the signature covers the
whole file, and it already says more than this mark could.
"""
import struct
import zlib
from datetime import datetime, timezone

SIGNATURE = b"\x89PNG\r\n\x1a\n"
AI_CODE = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"
SITE = "https://vuong.ai"
_KEY = b"DigitalSourceType"
_XMP_KEY = b"XML:com.adobe.xmp"


def png_chunks(data):
    """[(type, start, end)] of a whole PNG from IHDR to IEND, or None when it is not one."""
    if not data.startswith(SIGNATURE):
        return None
    chunks, at = [], len(SIGNATURE)
    while at + 12 <= len(data):
        size = struct.unpack(">I", data[at:at + 4])[0]
        kind, end = bytes(data[at + 4:at + 8]), at + 12 + size
        if end > len(data) or (not chunks and kind != b"IHDR"):
            return None
        chunks.append((kind, at, end))
        if kind == b"IEND":
            return chunks
        at = end
    return None


def mark_ai_png(data):
    """The same PNG with an "AI made this" note added; the very same bytes when there is nothing to do."""
    try:
        chunks = png_chunks(data)
        if not chunks:
            return data
        kinds = {kind for kind, _, _ in chunks}
        ours = _KEY + b"\0" + AI_CODE.encode()
        if b"caBX" in kinds or any(k == b"tEXt" and data[a + 8:b - 4] == ours for k, a, b in chunks):
            return data
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        notes = [_chunk(b"tEXt", ours)]
        notes += [_chunk(b"tEXt", key + b"\0" + text.encode("latin-1")) for key, text in (
            (b"Software", "NAOTA"), (b"Source", SITE), (b"Creation Time", stamp),
            (b"Description", "AI-generated image, made with NAOTA"))]
        # Photo tools read the code from XMP; a file may hold only one XMP packet, so never a second.
        if not any(k == b"iTXt" and data[a + 8:b].startswith(_XMP_KEY) for k, a, b in chunks):
            notes.append(_chunk(b"iTXt", _XMP_KEY + b"\0\0\0\0\0" + _xmp(stamp)))
        after_header = chunks[0][2]
        return bytes(data[:after_header]) + b"".join(notes) + bytes(data[after_header:])
    except Exception:  # the picture matters more than the note
        return data


def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def _xmp(stamp):
    return (
        '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about=""'
        ' xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/"'
        f' xmp:CreatorTool="NAOTA ({SITE})" xmp:CreateDate="{stamp}" Iptc4xmpExt:DigitalSourceType="{AI_CODE}"/>'
        '</rdf:RDF></x:xmpmeta><?xpacket end="r"?>').encode()
