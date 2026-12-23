"""Draw or edit a picture with the ChatGPT plan the owner is signed in to, and keep it in the brain."""
import asyncio
import base64
import json
import logging
import os
import re
import secrets
import time

import chatgpt_gateway as gateway
from async_guard import call_port, run_bounded
from chatgpt_gateway import VendorError
from image_reference import check_count, data_url, read_image, split_paths
from png_mark import mark_ai_png, png_chunks
from said_error import SaidError
from vault_paths import attachments_dir

log = logging.getLogger("naota.image")

SIZES = {"square": "1024x1024", "landscape": "1536x1024", "portrait": "1024x1536"}
QUALITIES = ("low", "medium", "high")
_ALIASES = {"1024x1024": "square", "1:1": "square", "vuông": "square",
            "1536x1024": "landscape", "16:9": "landscape", "3:2": "landscape", "horizontal": "landscape",
            "wide": "landscape", "ngang": "landscape",
            "1024x1536": "portrait", "9:16": "portrait", "2:3": "portrait", "vertical": "portrait",
            "tall": "portrait", "dọc": "portrait",
            "thấp": "low", "vừa": "medium", "cao": "high"}
IMAGE_MODEL = "gpt-image-2"
REST_S = 300
KNOWN_TRIES, FRESH_TRIES = 3, 3
# One call may be silent three times: before it starts, until the preview, until the picture.
WHOLE_TURN_S = 3 * gateway.SILENCE_S
INSTRUCTIONS = ("Draw exactly one picture with the image_generation tool, following the user's request. "
                "When pictures are attached, keep their product, label, text and faces true to them. "
                "Do not answer in words.")


def _choice(value, allowed, default):
    word = str(value or "").strip().lower()
    word = _ALIASES.get(word, word)
    return word if word in allowed else default


class ImageDrawer:
    def __init__(self, **ports):
        """ports: see cach-noi.md. Reads nothing and calls nobody yet."""
        self.ports = ports
        self.pick = ports["pick"]
        self._client = ports.get("client") or gateway.new_client
        self._now = ports.get("now") or time.time
        self._works = {}  # account -> host model that last drew for it

    async def draw(self, prompt, aspect_ratio="", quality="", images=(), vault_root=""):
        """The result dict of POST /image/generate. Raises SaidError with a sentence for the owner."""
        prompt = str(prompt or "").strip()
        if not prompt:
            raise SaidError("Thiếu lời tả ảnh cần vẽ (prompt).", "The description of the picture (prompt) is missing.")
        aspect, quality = _choice(aspect_ratio, SIZES, "square"), _choice(quality, QUALITIES, "medium")
        root = vault_root if vault_root and os.path.isdir(vault_root) else await self._ask("default_brain")
        if not root or not os.path.isdir(root):
            raise SaidError("Không thấy thư mục bộ não để cất ảnh.", "There is no brain folder to keep the picture in.")
        paths = split_paths(images, root)
        check_count(paths)
        samples = [await asyncio.to_thread(read_image, path, root) for path in paths]
        tool = {"type": "image_generation", "model": os.environ.get("NAOTA_IMAGE_MODEL") or IMAGE_MODEL,
                "size": SIZES[aspect], "quality": quality, "output_format": "png", "background": "opaque",
                "partial_images": 1}
        started = time.monotonic()
        try:
            image, model = await run_bounded(self._over_accounts(prompt, samples, tool), WHOLE_TURN_S)
        except asyncio.TimeoutError:
            raise _too_long() from None
        path = await asyncio.to_thread(self._keep, image, root)
        log.info("image drawn: %s, %s, %d samples, %.1f s", aspect, quality, len(samples), time.monotonic() - started)
        return {"ok": True, "rel_path": os.path.relpath(path, root).replace(os.sep, "/"), "abs_path": path,
                "file": os.path.basename(path), "size": SIZES[aspect], "quality": quality, "aspect": aspect,
                "provider": "openai-codex", "prompt": prompt, "refs": len(samples), "model": model}

    def not_ready(self):
        """None when drawing can be offered, else the sentence saying how to connect."""
        try:
            return None if self.ports["connected"]() else _not_signed_in().say(self.pick)
        except Exception:
            return None  # cannot tell: let the attempt itself speak

    # -- accounts

    async def _over_accounts(self, prompt, samples, tool):
        try:
            ready, spare = await self._ask("accounts")
        except Exception as err:
            log.warning("account list unavailable (%s), using the main one", type(err).__name__)
            ready, spare = [""], None
        ran_out, queue = None, list(dict.fromkeys(ready or []))
        if spare is not None and spare not in queue:
            queue.append(spare)
        for account in queue:
            if ran_out and account not in ready:
                break  # the resting one is only for when nobody else could even be asked
            session = await self._session(account)
            if not session:
                continue
            try:
                return await self._over_models(account, session, prompt, samples, tool)
            except VendorError as err:
                if err.is_quota:
                    ran_out = err
                    await self._try("rest", account, REST_S)
                    continue
                raise self._explain(err) from err
        if ran_out:
            raise self._explain(ran_out)
        if not await self._is_connected():
            raise _not_signed_in()
        raise SaidError("Không có tài khoản ChatGPT nào sẵn sàng: có thể đang tắt hoặc phiên đã hết hạn. Vào trang"
                        " Models để bật lại hoặc đăng nhập lại.",
                        "No ChatGPT account is ready: they may be switched off or signed out. Open the Models page"
                        " to switch one on or sign in again.")

    async def _session(self, account):
        try:
            session = await self._ask("session", account)
        except Exception as err:
            log.warning("a ChatGPT session could not be read (%s)", type(err).__name__)
            return None
        return session if session and session.get("access_token") and not session.get("dead") else None

    async def _is_connected(self):
        try:
            return bool(await self._ask("connected"))
        except Exception:
            return True

    # -- models of one account

    async def _over_models(self, account, session, prompt, samples, tool):
        tried = []
        async for model in self._candidates(account, tried):
            reason = await self._try("blocked")
            if reason:
                raise SaidError(str(reason), str(reason))
            tried.append(model)
            try:
                image = await self._call(session, model, prompt, samples, tool)
            except VendorError as err:
                if await self._try("is_lockout", err):
                    await self._try("report_lockout", account, err)
                    raise self._explain(err, locked=True) from err
                if not gateway.is_model_refusal(err, tool["model"]):
                    raise
                if self._works.get(account) == model:
                    del self._works[account]
                continue
            self._works[account] = model
            return image, model
        names = ", ".join(tried)
        raise SaidError(f"Gói ChatGPT này không cho vẽ bằng các model đã thử: {names}. Vào trang Models để đổi gói"
                        " hoặc tài khoản.",
                        f"This ChatGPT plan does not allow drawing with the models tried: {names}. Open the Models"
                        " page to change the plan or account.")

    async def _candidates(self, account, tried):
        """Host models worth a try, lazily: the account's own list is only asked for when the known one fails."""
        pinned = os.environ.get("NAOTA_IMAGE_HOST_MODEL")
        if pinned:
            yield pinned
            return
        if account in self._works:
            yield self._works[account]
        known = gateway.host_models(await self._try("known_models"))
        for model in [m for m in known if m not in tried][:KNOWN_TRIES]:
            yield model
        fresh = await self._try("fresh_models", account)
        for model in [m for m in gateway.host_models((fresh or []) + known) if m not in tried][:FRESH_TRIES]:
            yield model

    async def _call(self, session, model, prompt, samples, tool):
        """One request. The base64 of the finished image."""
        body = await asyncio.to_thread(_body, model, prompt, samples, tool)
        image = ""
        try:
            async with self._client() as client:
                events = gateway.stream_events(client, session, body)
                try:
                    async for event in events:
                        error = gateway.failure_in(event)
                        if error:
                            raise error
                        image = gateway.finished_image(event) or image
                        if gateway.is_done(event):
                            break  # the vendor may keep the line open for minutes more
                finally:
                    await events.aclose()
        except (VendorError, asyncio.CancelledError):
            raise
        except Exception as err:  # the line broke; a whole image that already came still counts
            if not image:
                raise _network_error(err) from err
        if not image:
            raise SaidError("ChatGPT trả lời xong nhưng không có ảnh. Gói đang dùng có thể chưa cho vẽ ảnh; xem ở trang"
                            " Models.", "ChatGPT finished without a picture. The plan in use may not include drawing;"
                            " see the Models page.")
        return image

    def _explain(self, err, locked=False):
        log.warning("ChatGPT refused to draw: HTTP %s", err.status or "-")
        code, said = f" (HTTP {err.status})" if err.status else "", err.said
        if locked:
            vi, en = "ChatGPT báo tài khoản bị khoá nên đã dừng hẳn. Kiểm tra tài khoản rồi nối lại ở trang Models.", \
                     "ChatGPT says the account is locked, so everything stopped. Check it, then reconnect on the Models page."
        elif err.is_quota:
            vi, en = "Tài khoản ChatGPT đã hết lượt. Chờ gói có lượt lại, hoặc nối thêm tài khoản ở trang Models.", \
                     "ChatGPT is out of quota. Wait for it to refill, or connect another account on the Models page."
        elif err.status == 401:
            vi, en = "ChatGPT không nhận phiên đăng nhập này. Vào trang Models để đăng nhập lại.", \
                     "ChatGPT did not accept this sign-in. Open the Models page and sign in again."
        elif err.status >= 500:
            vi, en = "Máy chủ ChatGPT đang trục trặc. Thử lại sau ít phút.", \
                     "ChatGPT's servers are having trouble. Try again in a few minutes."
        else:
            vi, en = "ChatGPT không vẽ yêu cầu này.", "ChatGPT did not draw this request."
        return SaidError(vi + (f" Lời của ChatGPT: {said}" if said else "") + code,
                         en + (f" ChatGPT said: {said}" if said else "") + code)

    # -- keeping the file

    def _keep(self, image, root):
        try:
            text = image.partition(",")[2] if image.startswith("data:") else image
            data = base64.b64decode("".join(text.split()), validate=True)
        except ValueError:
            data = b""
        if not png_chunks(data):
            raise SaidError("Ảnh ChatGPT gửi về bị hỏng nên không cất. Thử vẽ lại.",
                            "The picture ChatGPT sent is damaged, so it was not kept. Try again.")
        data = mark_ai_png(data)
        temp = ""
        try:
            folder = attachments_dir(root)
            stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(self._now()))
            path = os.path.join(folder, f"naota-img-{stamp}-{secrets.token_hex(4)}.png")
            temp = path + ".part"
            with open(temp, "xb") as f:
                f.write(data)
            os.replace(temp, path)
            return path
        except OSError as err:
            if temp and os.path.exists(temp):
                os.remove(temp)
            raise SaidError(f"Vẽ xong nhưng không ghi được ảnh vào bộ não: {err.strerror or 'lỗi ổ đĩa'}. Kiểm tra ổ đĩa"
                            " còn chỗ và cho phép ghi.",
                            f"The picture was drawn but could not be saved in the brain: {err.strerror or 'disk error'}."
                            " Check free space and write permission.") from err

    # -- handed-in functions

    async def _ask(self, port, *args):
        return await call_port(self.ports[port], *args)

    async def _try(self, port, *args):
        try:
            return await run_bounded(self._ask(port, *args), gateway.CONNECT_S)
        except Exception as err:
            log.info("%s unavailable (%s)", port, type(err).__name__)
            return []


def _body(model, prompt, samples, tool):
    content = [{"type": "input_text", "text": prompt}]
    content += [{"type": "input_image", "image_url": data_url(image)} for image in samples]
    return json.dumps({
        "model": model, "store": False, "stream": True, "instructions": INSTRUCTIONS,
        "input": [{"type": "message", "role": "user", "content": content}], "tools": [tool],
        "tool_choice": {"type": "allowed_tools", "mode": "required", "tools": [{"type": "image_generation"}]},
    }, ensure_ascii=False).encode("utf-8", "replace")


def _not_signed_in():
    return SaidError("Chưa đăng nhập ChatGPT nên chưa vẽ được. Vào trang Models, chọn ChatGPT rồi đăng nhập.",
                     "ChatGPT is not connected, so nothing can be drawn. Open the Models page, choose ChatGPT and sign in.")


def _too_long():
    return SaidError("Chờ ChatGPT quá lâu mà chưa có ảnh. Thử lại, hoặc chọn độ kỹ thấp hơn.",
                     "ChatGPT took too long and no picture came. Try again, or choose a lower quality.")


def _network_error(err):
    name = type(err).__name__
    log.warning("the call to ChatGPT broke: %s", name)
    if re.search("Read.*Timeout|WriteTimeout", name):
        return _too_long()
    return SaidError("Không nối được tới ChatGPT, hoặc mạng bị đứt giữa chừng. Kiểm tra mạng rồi thử lại.",
                     "ChatGPT could not be reached, or the connection broke. Check the network and try again.")
