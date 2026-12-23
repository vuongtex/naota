"""Drawing with the ChatGPT plan, against a pretend vendor. Codes in brackets are the requirement's."""
import asyncio
import base64
import json
import logging
import os
import struct
import sys
import tempfile
import threading
import time
import types
import zlib
from contextlib import contextmanager

import httpx

from _case_runner import case, raises, run_cases
import chatgpt_gateway as gateway
import image_draw
import image_reference
from image_draw import ImageDrawer
from image_tool import DESCRIPTION, NAME, SCHEMA, embed_line, make_image_handler, register_image_tool
from png_mark import AI_CODE, mark_ai_png, png_chunks
from said_error import SaidError
from vault_paths import attachments_dir


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(shade=0, extra=b""):
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) + extra
            + chunk(b"IDAT", zlib.compress(bytes([0, shade]))) + chunk(b"IEND", b""))


def b64(data):
    return base64.b64encode(data).decode()


def done_item(data):
    return {"type": "response.output_item.done", "item": {"type": "image_generation_call", "status": "completed",
                                                          "result": b64(data)}}


PARTIAL = {"type": "response.image_generation_call.partial_image", "partial_image_b64": b64(png(9)),
           "item": {"type": "image_generation_call", "result": b64(png(9))}}
COMPLETED = {"type": "response.completed", "response": {"output": []}}
OK = [PARTIAL, done_item(png(1)), COMPLETED]


def refused(model):
    return httpx.Response(400, json={"detail": f"The '{model}' model is not supported when using Codex with a "
                                               "ChatGPT account."})


class Lines(httpx.AsyncByteStream):
    """An event stream; after its lines it may break, or stay open until closed."""

    def __init__(self, lines, then=None):
        self.lines, self.then, self.closed = lines, then, False

    async def __aiter__(self):
        for line in self.lines:
            raw = line if isinstance(line, bytes) else b"data: " + json.dumps(line).encode() + b"\r\n\r\n"
            for at in range(0, len(raw), 50):
                yield raw[at:at + 50]
        if self.then == "hang":
            await asyncio.sleep(3600)
        if self.then:
            raise self.then

    async def aclose(self):
        self.closed = True


class Vendor:
    """Accounts, models and the gateway. `script`: account -> answer, or (account, model) -> answer."""

    def __init__(self, script=None, ready=("A",), spare=None, known=("m1",), **changes):
        self.script, self.calls, self.rested, self.locked, self.streams = script or {}, [], [], [], []
        self.fresh_asked = []
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = os.path.join(self.tmp.name, "nao")
        os.makedirs(self.root)
        ports = {
            "accounts": lambda: (list(ready), spare),
            "session": lambda a: {"access_token": f"tok-{a}", "account_id": f"id-{a}"},
            "rest": lambda a, s: self.rested.append((a, s)), "blocked": lambda: "",
            "is_lockout": lambda err: "deactivated" in str(err),
            "report_lockout": lambda a, err: self.locked.append(a),
            "known_models": lambda: list(known), "fresh_models": self.fresh, "connected": lambda: True,
            "default_brain": lambda: self.root, "pick": lambda vi, en: vi,
            "client": lambda: httpx.AsyncClient(transport=httpx.MockTransport(self.answer))}
        self.drawer = ImageDrawer(**{**ports, **changes})

    def fresh(self, account):
        self.fresh_asked.append(account)
        return []

    async def answer(self, request):
        account = request.headers["authorization"].removeprefix("Bearer tok-")
        body = json.loads(request.content)
        self.calls.append((account, body["model"]))
        self.last = (request, body)
        reply = self.script.get((account, body["model"]), self.script.get(account, OK))
        if callable(reply):
            reply = reply(request, body)
            if asyncio.iscoroutine(reply):
                reply = await reply
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, httpx.Response):
            return reply
        stream = reply if isinstance(reply, Lines) else Lines(reply)
        self.streams.append(stream)
        return httpx.Response(200, stream=stream)

    def draw(self, prompt="bánh trung thu", *args, **kw):
        return asyncio.run(self.drawer.draw(prompt, *args, **kw))

    def fails(self, *args, **kw):
        return raises(SaidError, self.draw, *args, **kw)

    def put(self, path, data):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        return full


@contextmanager
def vendor(*args, **kw):
    v = Vendor(*args, **kw)
    try:
        yield v
    finally:
        v.tmp.cleanup()


def saved(done):
    with open(done["abs_path"], "rb") as f:
        return f.read()


# -- the request

@case("H1 H2 example 1 sizes, defaults, odd spellings")
def sizes():
    with vendor() as v:
        for aspect, quality, want in (("", "", ("square", "1024x1024", "medium")),
                                      (" Landscape ", "HIGH", ("landscape", "1536x1024", "high")),
                                      ("portrait", "low", ("portrait", "1024x1536", "low")),
                                      ("cinema", 7, ("square", "1024x1024", "medium"))):
            done = v.draw("x", aspect, quality)
            assert (done["aspect"], done["size"], done["quality"]) == want
            tool = v.last[1]["tools"][0]
            assert (tool["size"], tool["quality"]) == want[1:]
        assert "lời tả" in v.fails("  ").vi


@case("3 the gateway contract: headers and body")
def contract():
    with vendor() as v:
        done = v.draw("ly cà phê")
        request, body = v.last
        assert str(request.url) == "https://chatgpt.com/backend-api/codex/responses" and request.method == "POST"
        for name, value in {"chatgpt-account-id": "id-A", "openai-beta": "responses=experimental",
                            "originator": "codex_cli_rs", "accept": "text/event-stream",
                            "user-agent": "naota/0.3 (codex)"}.items():
            assert request.headers[name] == value, name
        assert request.headers["session_id"] and int(request.headers["content-length"]) == len(request.content)
        assert body["store"] is False and body["stream"] is True and 0 < len(body["instructions"]) <= 250
        assert body["tools"] == [{"type": "image_generation", "model": "gpt-image-2", "size": "1024x1024",
                                  "quality": "medium", "output_format": "png", "background": "opaque", "partial_images": 1}]
        assert body["tool_choice"] == {"type": "allowed_tools", "mode": "required", "tools": [{"type": "image_generation"}]}
        assert body["input"][0]["content"] == [{"type": "input_text", "text": "ly cà phê"}]
        assert set(done) == set("ok rel_path abs_path file size quality aspect provider prompt refs model".split())
        assert done["provider"] == "openai-codex" and done["refs"] == 0


@case("H3 H4 example 2, 3 samples go whole; a bad one stops everything before the network")
def samples():
    with vendor() as v:
        jpg = b"\xff\xd8\xff" + bytes(3000)
        v.put("attachments/hop-tra.JPG", jpg)
        full = v.put("anh/b.webp", b"RIFF0000WEBPxx")
        v.put("attachments/a, b.png", png())
        done = v.draw("x", images=["attachments/hop-tra.JPG", "", full])
        urls = [c["image_url"] for c in v.last[1]["input"][0]["content"][1:]]
        assert done["refs"] == 2 and urls == ["data:image/jpeg;base64," + b64(jpg),
                                              "data:image/webp;base64," + b64(b"RIFF0000WEBPxx")]
        assert v.draw("x", images="attachments/hop-tra.JPG\nanh/b.webp, ")["refs"] == 2
        assert v.draw("x", images="attachments/a, b.png")["refs"] == 1
        v.put("rong.png", b"")
        v.put("chu.png", b"hello")
        v.put("x.pdf", b"%PDF")
        with open(v.put("nang.png", png()), "ab") as f:
            f.truncate(12 * 1024 * 1024 + 1)
        with open(v.put("vua.png", png()), "ab") as f:
            f.truncate(12 * 1024 * 1024 - 1)
        v.calls.clear()
        for name, word in (("khong-co.png", "không tìm thấy"), ("rong.png", "0 byte"), ("chu.png", "không phải ảnh"),
                           ("x.pdf", "png"), ("nang.png", "12.0 MB, giới hạn là 12 MB"), ("anh", "chỉ nhận")):
            err = v.fails("x", images=["anh/b.webp", name])
            assert name in err.vi and word in err.vi and name in err.en, err.vi
        assert "5 ảnh" in v.fails("x", images=["anh/b.webp"] * 5).vi
        assert not v.calls
        assert v.draw("x", images=["vua.png"] * 4)["refs"] == 4


@case("H5 H6 example 4 nothing outside the brain, and the exception is only for whoever passes one")
def fences():
    with vendor() as v:
        outside = os.path.join(v.tmp.name, "secret.png")
        with open(outside, "wb") as f:
            f.write(png())
        with open(os.path.join(v.tmp.name, "nao-khac.png"), "wb") as f:
            f.write(png())
        paths = [outside, "../secret.png", "a/../../secret.png", "../../.ssh/id_rsa", "../nao-khac.png", "..%2Fsecret.png"]
        try:
            os.symlink(outside, os.path.join(v.root, "loi-tat.png"))
            paths.append("loi-tat.png")
        except OSError:
            print("      (no right to make a symlink here: that path is not tried)")
        for path in paths:
            assert "trong bộ não" in v.fails("x", images=[path]).vi, path
        assert not v.calls
        read = image_reference.read_image
        assert read(outside, v.root, allow=lambda p: p == os.path.realpath(outside))["mime"] == "image/png"

        def broken(path):
            raise RuntimeError
        raises(SaidError, read, outside, v.root, allow=broken)
        raises(SaidError, read, outside, v.root, allow=lambda p: False)


# -- models

@case("H7 example 6 a refused host model: the next one, remembered next time")
def host_model():
    with vendor({("A", "m1"): refused("m1")}, known=("chatgpt-web", "m1-codex", "m1", "m2")) as v:
        assert v.draw()["model"] == "m2"
        assert v.draw()["model"] == "m2"
        assert v.calls == [("A", "m1"), ("A", "m2"), ("A", "m2")]
        v.script = {("A", "m2"): refused("m2")}  # remembered, and now refused: forgotten
        assert v.draw()["model"] == "m1"
        assert v.draw()["model"] == "m1" and len(v.calls) == 6


@case("H7 L3-6 an old list: ask this very account for a new one; not for ever")
def fresh_list():
    script = {(a, f"old{i}"): refused("old") for i in range(9) for a in "AB"}
    script["A"] = httpx.Response(429, text="{}")
    script[("B", "new")] = OK
    with vendor(script, ready=("A", "B"), known=[f"old{i}" for i in range(9)]) as v:
        script[("A", "old0")] = httpx.Response(429, json={})
        asked = []
        v.drawer.ports["fresh_models"] = lambda a: asked.append(a) or ["old0", "new"]
        assert v.draw()["model"] == "new" and asked == ["B"]
        v.drawer.ports["fresh_models"] = lambda a: 1 / 0
        del script[("B", "new")]
        script["B"] = refused("x")
        v.calls.clear()
        err = v.fails()
        assert "old0" in err.vi and "Models" in err.vi and len([c for c in v.calls if c[0] == "B"]) <= 7


@case("H7 what counts as a model refusal")
def refusal_kinds():
    def is_refusal(text, status=0, image=""):
        return gateway.is_model_refusal(gateway.VendorError(text, status), image)
    for text in ('{"error":{"code":"model_not_found","message":"x"}}', "The model `m` does not exist",
                 "Tool choice 'image_generation' not found in 'tools' parameter.",
                 '{"type":"error","error":{"message":"You do not have access to this model"}}'):
        assert is_refusal(text, 404) and is_refusal(text), text
        assert not is_refusal(text, 401) and not is_refusal(text, 500)
    for text in ("Your request was rejected by our safety system, the model is not allowed to draw this",
                 '{"type":"response.failed","response":{"model":"m","error":{"message":"feature not available now"}}}',
                 "The usage_limit_reached model not available"):
        assert not is_refusal(text, 400), text
    assert not is_refusal("The model gpt-image-2 does not exist", 404, "gpt-image-2")
    assert gateway.host_models([]) == ["gpt-5.5"] and gateway.host_models(["chatgpt-web"]) == ["gpt-5.5"]


@case("3 environment: a pinned host model is the only one tried; the drawing model can change")
def pinned():
    os.environ.update(NAOTA_IMAGE_HOST_MODEL="ghim", NAOTA_IMAGE_MODEL="gpt-image-x")
    try:
        with vendor({"A": refused("ghim")}) as v:
            assert "ghim" in v.fails().vi and v.calls == [("A", "ghim")]
            assert v.last[1]["tools"][0]["model"] == "gpt-image-x"
    finally:
        del os.environ["NAOTA_IMAGE_HOST_MODEL"], os.environ["NAOTA_IMAGE_MODEL"]


@case("H8 L3-2 L3-7 any other failure stops at once with the vendor's words")
def other_failures():
    text = "Your request was rejected by the safety system: public figure."
    for reply in (httpx.Response(400, json={"error": {"message": text, "code": "moderation_blocked"}}),
                  [PARTIAL, {"type": "response.failed", "response": {"model": "m1", "error": {"message": text}}}]):
        with vendor({"A": reply}, ready=("A", "B"), known=("m1", "m2")) as v:
            err = v.fails()
            assert text in err.vi and "{" not in err.vi and len(v.calls) == 1 and not v.rested
    with vendor({"A": httpx.Response(401, json={"detail": "token eyJhbGciOiJIUzI1NiIsInR5 expired"})}, ready=("A", "B")) as v:
        err = v.fails()
        assert "đăng nhập lại" in err.vi and "HTTP 401" in err.vi and "eyJ" not in err.vi and len(v.calls) == 1
    with vendor({"A": httpx.Response(502, text="<html>bad gateway</html>")}) as v:
        err = v.fails()
        assert "HTTP 502" in err.vi and "html" not in err.vi and len(v.calls) == 1


# -- accounts

QUOTA = httpx.Response(429, json={"error": {"message": "limit"}})


@case("H9 examples 5, 8 the owner's order; out of quota moves on and rests only that one")
def account_order():
    with vendor({"A": lambda *a: httpx.Response(429, json={})}, ready=("A", "C")) as v:
        v.draw()
        assert [c[0] for c in v.calls] == ["A", "C"] and v.rested == [("A", 300)]
    for word in ("usage_limit_reached", "quota_exceeded"):
        with vendor({"A": [{"type": "error", "error": {"code": word}}]}, ready=("A", "C")) as v:
            v.draw()
            assert v.rested == [("A", 300)]
    with vendor({"A": httpx.Response(403, json={"error": {"message": "rate slow down"}})}, ready=("A", "C")) as v:
        v.fails()
        assert not v.rested and len(v.calls) == 1


@case("H9 signed out, dead, resting, all empty")
def account_states():
    def session(a):
        if a == "slow":
            raise RuntimeError("refresh failed")
        return {"out": None, "dead": {"access_token": "t", "account_id": "i", "dead": True}}.get(
            a, {"access_token": f"tok-{a}", "account_id": a})
    with vendor(ready=("out", "dead", "slow", "C"), session=session) as v:
        v.draw()
        assert [c[0] for c in v.calls] == ["C"]
    with vendor({"R": httpx.Response(429, json={"detail": "Resets at 9pm"})}, ready=(), spare="R") as v:
        err = v.fails()
        assert "hết lượt" in err.vi and "Resets at 9pm" in err.vi and [c[0] for c in v.calls] == ["R"]
    with vendor({"A": httpx.Response(429, json={})}, ready=("A", "out"), spare="R", session=session) as v:
        assert "hết lượt" in v.fails().vi and [c[0] for c in v.calls] == ["A"]
    with vendor(ready=("out",), spare="R", session=session) as v:
        v.draw()
        assert [c[0] for c in v.calls] == ["R"]

    def broken():
        raise RuntimeError
    with vendor(accounts=broken) as v:
        v.draw()
        assert [c[0] for c in v.calls] == [""]


@case("H10 example 9 a locked account stops everything; a cut card is never called")
def lockout():
    both = httpx.Response(429, json={"error": {"message": "account deactivated", "code": "usage_limit_reached"}})
    with vendor({"A": both}, ready=("A", "C"), known=("m1", "m2")) as v:
        assert "khoá" in v.fails().vi
        assert v.locked == ["A"] and len(v.calls) == 1 and not v.rested
    with vendor(blocked=lambda: "Thẻ ChatGPT đang ngắt từ 9 giờ") as v:
        assert v.fails().vi == "Thẻ ChatGPT đang ngắt từ 9 giờ" and not v.calls


@case("H14 three different sentences, and no picture at all")
def three_sentences():
    with vendor(ready=(), connected=lambda: False) as v:
        first = v.fails().vi
        assert v.drawer.not_ready() == first
    with vendor(ready=()) as v:
        second = v.fails().vi
        assert v.drawer.not_ready() is None
    with vendor({"A": [PARTIAL, COMPLETED]}) as v:
        third = v.fails().vi
    assert len({first, second, third}) == 3 and all("Models" in s for s in (first, second, third))


# -- the stream

@case("H11 H12 L3-5 only whole pictures; done means done; noise is skipped; the last one wins")
def stream_shapes():
    with vendor({"A": Lines(OK, then="hang")}) as v:
        start = time.perf_counter()
        assert png_chunks(saved(v.draw())) and time.perf_counter() - start < 5 and v.streams[0].closed
    noise = [b"\n", b": ping\n", b"event: x\n", b"data: {broken\n", b"data: [1]\n", {"type": "new.kind"}]
    c2pa = [png(i, chunk(b"caBX", b"sig")) for i in (1, 2)]
    with vendor({"A": noise + [done_item(c2pa[0])] + noise + [done_item(c2pa[1])]}) as v:
        assert saved(v.draw()) == c2pa[1]  # no completed event, still an image
    deep = {"type": "response.completed", "response": {"output": [{"x": [{"type": "image_generation_call",
                                                                          "result": b64(c2pa[0])}]}]}}
    with vendor({"A": [deep]}) as v:
        assert saved(v.draw()) == c2pa[0]
    with vendor({"A": Lines([done_item(c2pa[0])], then=httpx.ReadError("reset"))}) as v:
        assert saved(v.draw()) == c2pa[0]
    with vendor({"A": Lines([PARTIAL], then=httpx.ReadError("reset"))}) as v:
        assert "mạng" in v.fails().vi and len(v.calls) == 1


@case("C1 [DONE] is the end: the picture, or its absence, is told at once though the line stays open")
def done_line():
    for mark in (b"data: [DONE]\n\n", b"data:[DONE]\r\n"):
        start = time.perf_counter()
        with vendor({"A": Lines([PARTIAL, done_item(png(1)), mark], then="hang")}) as v:
            assert png_chunks(saved(v.draw())) and v.streams[0].closed
        with vendor({"A": Lines([PARTIAL, mark], then="hang")}, ready=("A", "B"), known=("m1", "m2")) as v:
            assert "không có ảnh" in v.fails().vi and len(v.calls) == 1 and v.streams[0].closed
        assert time.perf_counter() - start < 5


@case("C2 gpt-5.5 leads when the list has it, is not tried when it has not, and yields to a remembered one")
def first_host():
    with vendor(known=("gpt-6", "gpt-5.5-codex", "gpt-5.5")) as v:
        assert v.draw()["model"] == "gpt-5.5" and len(v.calls) == 1
    with vendor({"A": refused("x")}, known=("gpt-6", "gpt-5-mini"), fresh_models=lambda a: ["gpt-7"]) as v:
        v.fails()
        assert [m for _, m in v.calls] == ["gpt-6", "gpt-5-mini", "gpt-7"]
    with vendor({("A", "gpt-5.5"): refused("gpt-5.5")}, known=("gpt-6", "gpt-5.5")) as v:
        v.draw()
        v.draw()
        assert [m for _, m in v.calls] == ["gpt-5.5", "gpt-6", "gpt-6"]


@case("H13 L3-4 waiting limits: 20 s to connect, 5 minutes of silence, an end to the whole turn")
def waits():
    client = gateway.new_client()
    assert (client.timeout.connect, client.timeout.read) == (20, 300)
    for error, word in ((httpx.ConnectTimeout("x"), "Không nối được"), (httpx.ConnectError("x"), "Không nối được"),
                        (httpx.ReadTimeout("x"), "quá lâu")):
        with vendor({"A": error}, ready=("A", "B")) as v:
            assert word in v.fails().vi and len(v.calls) == 1
    keep, image_draw.WHOLE_TURN_S = image_draw.WHOLE_TURN_S, 0.3
    try:
        with vendor({"A": Lines([PARTIAL], then="hang")}) as v:
            assert "quá lâu" in v.fails().vi and v.streams[0].closed
    finally:
        image_draw.WHOLE_TURN_S = keep


# -- keeping

@case("H15 the attachments folder, however the owner spelled it")
def attachments():
    for name, reused in (("Attachments", True), ("05 - Attachments", True), ("3_attachments", True),
                         ("07.ATTACHMENTS", True), ("my attachments", False), ("attachments2", False)):
        with tempfile.TemporaryDirectory() as root:
            assert attachments_dir(root, create=False) == ""
            os.mkdir(os.path.join(root, name))
            found = os.path.basename(attachments_dir(root))
            assert found == (name if reused else "attachments"), name
            assert len(os.listdir(root)) == (1 if reused else 2)


@case("H16 H17 names, no overwriting, no leftovers, default brain")
def keeping():
    with vendor(now=lambda: 1_800_000_000) as v:
        os.mkdir(os.path.join(v.root, "05 - Attachments"))
        two = [v.draw(vault_root=os.path.join(v.tmp.name, "gone")) for _ in range(2)]
        assert two[0]["file"] != two[1]["file"]
        for done in two:
            assert done["file"].startswith("naota-img-2027") and done["file"].endswith(".png")
            assert done["rel_path"] == "05 - Attachments/" + done["file"] and os.path.isabs(done["abs_path"])
        real, os.replace = os.replace, lambda *a: (_ for _ in ()).throw(OSError(28, "disk full"))
        try:
            assert "disk full" in v.fails().vi
        finally:
            os.replace = real
        assert len(os.listdir(os.path.join(v.root, "05 - Attachments"))) == 2
        for bad in ("@@@", b64(b"GIF89a..."), b64(png()[:-20])):
            v.script["A"] = [{"type": "image_generation_call", "result": bad}, COMPLETED]
            assert "hỏng" in v.fails().vi
        assert len(os.listdir(os.path.join(v.root, "05 - Attachments"))) == 2
    with vendor(default_brain=lambda: None) as v:
        assert "bộ não" in v.fails().vi and not v.calls


# -- the AI mark

@case("H18 example 7, H20 L3-11 a signed picture is kept byte for byte, whatever old settings say")
def signed():
    data = png(3, chunk(b"caBX", b"manifest"))
    assert mark_ai_png(data) == data
    with vendor({"A": [done_item(data), COMPLETED]}, settings={"image": {"strip_c2pa": True}}) as v:
        assert saved(v.draw()) == data


@case("H19 H21 L3-10 the mark: added once, nothing else moves, broken input untouched")
def marking():
    xmp = chunk(b"iTXt", b"XML:com.adobe.xmp\0\0\0\0\0<old/>")
    for data in (png(5), png(5, xmp + chunk(b"tEXt", b"Software\0Other"))):
        out = mark_ai_png(data)
        assert AI_CODE.encode() in out and b"NAOTA" in out and b"https://vuong.ai" in out and b"Creation Time" in out
        old = [data[a:b] for _, a, b in png_chunks(data)]
        new = [out[a:b] for _, a, b in png_chunks(out)]
        assert [c for c in new if c in old] == old and out.count(b"XML:com.adobe.xmp") == 1
        for raw in new:
            assert struct.unpack(">I", raw[-4:])[0] == zlib.crc32(raw[4:-4])
        assert mark_ai_png(out) == out
    for data in (b"", b"abc", png()[:40], png()[:-12], b"\xff\xd8\xff123", png()[:8] + chunk(b"IDAT", b"")):
        assert mark_ai_png(data) == data
    assert mark_ai_png(None) is None
    try:
        from PIL import Image
    except ImportError:
        return print("      (Pillow is not here: opening the marked file with it was not tried)")
    import io
    picture = Image.open(io.BytesIO(mark_ai_png(png(77))))
    assert picture.getpixel((0, 0)) == 77 and picture.text["DigitalSourceType"] == AI_CODE


# -- the tool and the address

def call_tool(v, args):
    return asyncio.run(make_image_handler(v.drawer)(args, types.SimpleNamespace(vault_root=v.root)))


@case("H22 H23 H24 H25 L3-1 L3-8 example 10 the tool; loi-noi 1 the embed line keeps its spaces")
def the_tool():
    with vendor() as v:
        given = {}
        register_image_tool(types.SimpleNamespace(register_tool=lambda **kw: given.update(kw)), v.drawer)
        assert given["name"] == NAME == "naota_generate_image" and given["min_mode"] == "safe" and given["check_fn"]() is None
        assert len(DESCRIPTION) <= 850 and sum(len(p["description"]) for p in SCHEMA["properties"].values()) <= 500
        assert set(SCHEMA["properties"]) == {"prompt", "aspect_ratio", "quality", "images"}
        os.mkdir(os.path.join(v.root, "05 - Attachments"))
        v.put("05 - Attachments/lan.png", png())
        text = call_tool(v, {"prompt": "chị Lan [áo dài]\n(đỏ) " + "rất đẹp " * 60, "image": "05%20-%20Attachments/lan.png"})
        assert "1024x1024" in text and "medium" in text and "1 ảnh mẫu" in text and "đồng ý" in text and "ảnh AI" in text
        line = next(x for x in text.splitlines() if x.startswith("!["))
        assert line.startswith("![chị Lan áo dài đỏ rất") and "](05 - Attachments/naota-img-" in line and "%20" not in text
        path = line.rsplit("(", 1)[1][:-1]
        assert os.path.isfile(os.path.join(v.root, path)), "the path in the line is the file's own"
        assert len(text) - 2 * len(path) <= 500
        assert "đồng ý" not in call_tool(v, {"prompt": "x", "images": None})
        assert call_tool(v, {"prompt": ""}).startswith("ERROR") and call_tool(v, None).startswith("ERROR")
        assert embed_line("a (1).png", "") == "![](a (1).png)"
    with vendor(connected=lambda: False, ready=()) as v:
        assert "đăng nhập" in v.drawer.not_ready() and call_tool(v, {"prompt": "x"}).startswith("ERROR: Chưa đăng nhập")


@case("3 POST /image/generate")
def the_route():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from image_routes import make_image_router
    with vendor() as v:
        app = FastAPI()
        app.include_router(make_image_router(v.drawer, lambda brain: {"brain": v.root}.get(brain)))
        web = TestClient(app)
        v.put("a.png", png())
        v.put("b.png", png())
        got = web.post("/image/generate", data={"prompt": "x", "aspect_ratio": "landscape", "quality": "low",
                                                "brain": "brain", "images": "a.png\nb.png"})
        assert got.status_code == 200 and got.json()["refs"] == 2 and got.json()["size"] == "1536x1024"
        got = web.post("/image/generate", data={"prompt": "x", "brain": "la", "images": "c.png"})
        assert got.status_code == 400 and got.json()["ok"] is False and "c.png" in got.json()["error"]
        assert web.post("/image/generate", content=b"{").status_code == 400


# -- together

@case("L3-9 two at once keep apart; the server breathes; stopping closes the line")
def together():
    async def two(v):
        async def slow(request, body):
            await asyncio.sleep(0.05)
            shade = int(body["input"][0]["content"][0]["text"])
            return [done_item(png(shade, chunk(b"caBX", b"s"))), COMPLETED]
        v.script["A"] = slow
        done = await asyncio.gather(*[v.drawer.draw(str(i)) for i in range(6)])
        assert [saved(d) for d in done] == [png(i, chunk(b"caBX", b"s")) for i in range(6)]
    with vendor() as v:
        asyncio.run(two(v))

    async def breathing(v):
        big = png()[:100] + os.urandom(12 * 1024 * 1024 - 200)
        for i in range(4):
            v.put(f"{i}.png", big)
        v.drawer._client = lambda: httpx.AsyncClient(transport=Sink())
        longest, last, on = 0.0, time.perf_counter(), True

        async def pulse():
            nonlocal longest, last
            while on:
                await asyncio.sleep(0.005)
                now = time.perf_counter()
                longest, last = max(longest, now - last), now
        beat = asyncio.ensure_future(pulse())
        await v.drawer.draw("x", images=[f"{i}.png" for i in range(4)])
        on = False
        await beat
        return longest
    with vendor() as v:
        longest = asyncio.run(breathing(v))
        assert longest < 0.35, longest

    async def stopped(v):
        task = asyncio.ensure_future(v.drawer.draw("x"))
        while not v.streams:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.sleep(0.05)
        return v.streams[0].closed
    with vendor({"A": Lines([PARTIAL], then="hang")}) as v:
        assert asyncio.run(stopped(v))


class Sink(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request):
        async for _ in request.stream:
            await asyncio.sleep(0)
        return httpx.Response(200, stream=Lines(OK))


@case("L3-3 the log holds no prompt, no picture, no key; samples are not copied")
def quiet_log():
    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(handler.format(record))
    root = logging.getLogger()
    level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        for reply in (OK, httpx.Response(400, json={"error": {"message": "bí mật tok-A"}}), httpx.ReadError("bí mật")):
            with vendor({"A": reply}) as v:
                v.put("mau.png", png(8))
                try:
                    v.draw("lời tả bí mật", images=["mau.png"])
                except SaidError:
                    pass
                files = [f for _, _, names in os.walk(v.root) for f in names]
                assert len(files) == (2 if reply is OK else 1)
    finally:
        root.removeHandler(handler)
        root.setLevel(level)
    ours = [x for x in lines if "HTTP Request" not in x]
    text = "\n".join(lines)
    assert ours and "bí mật" not in text and "tok-A" not in text and b64(png(8)) not in text


if __name__ == "__main__":
    assert threading.active_count() == 1 and "PIL" not in sys.modules  # importing starts nothing
    run_cases()
