"""The naota_generate_image tool: how it is described to the model, and what it answers."""
import re

from said_error import SaidError

ALT_CHARS = 125  # what screen readers take in one breath
NAME = "naota_generate_image"
DESCRIPTION = (
    "Create a new image, or edit and restage existing ones, with the owner's signed-in ChatGPT plan (no API key). "
    "Works whatever model is answering. Use it whenever the owner asks to draw, design, retouch or combine pictures. "
    "If the owner gave a picture and wants the result to follow it, you MUST pass that file's path in `images`: "
    "ChatGPT then sees the real picture. Never replace it with a description in words. "
    "One image takes from half a minute to a few minutes. "
    "When it is done, put the ready-made embed line from the result into your reply so the owner sees the image.")
SCHEMA = {
    "type": "object",
    "properties": {
        "prompt": {"type": "string", "description": "What to draw or change, in full: subject, setting, style, any "
                                                    "text to appear."},
        "aspect_ratio": {"type": "string", "enum": ["square", "landscape", "portrait"],
                         "description": "Frame. Default square."},
        "quality": {"type": "string", "enum": ["low", "medium", "high"], "description": "Detail. Default medium."},
        "images": {"type": "array", "items": {"type": "string"},
                   "description": "Up to 4 sample images, each under 12 MB (png, jpg, webp, gif), as paths inside the "
                                  "brain, for example attachments/a.jpg."},
    },
    "required": ["prompt"],
}


def make_image_handler(drawer):
    async def handler(args, call):
        args = args if isinstance(args, dict) else {}
        try:
            done = await drawer.draw(args.get("prompt"), args.get("aspect_ratio"), args.get("quality"),
                                     args.get("images") or args.get("image") or (),
                                     getattr(call, "vault_root", "") or "")
        except SaidError as err:
            return "ERROR: " + err.say(drawer.pick)
        return describe(done, drawer.pick)
    return handler


def register_image_tool(ctx, drawer):
    """The drawing half of the image-chatgpt plugin's register(ctx)."""
    ctx.register_tool(name=NAME, description=DESCRIPTION, handler=make_image_handler(drawer), min_mode="safe",
                      check_fn=drawer.not_ready, schema=SCHEMA)


def embed_line(rel_path, prompt):
    """A Markdown image. The path stays as it is, spaces too: the chat page, Telegram and Zalo read that form."""
    alt = " ".join(re.sub(r"[\[\]()<>!`*_\\|\"]", " ", prompt).split())
    if len(alt) > ALT_CHARS:
        alt = alt[:ALT_CHARS].rsplit(" ", 1)[0]
    return f"![{alt}]({rel_path})"


def describe(done, pick):
    refs, path = done["refs"], done["rel_path"]
    text = pick(f"Đã có ảnh. Cỡ {done['size']}, độ kỹ {done['quality']}, dựng theo {refs} ảnh mẫu.\nNằm ở: {path}\n"
                "Chép nguyên dòng sau vào câu trả lời để ảnh hiện ra:\n",
                f"The image is ready. Size {done['size']}, quality {done['quality']}, based on {refs} sample image(s).\n"
                f"Saved at: {path}\nCopy this line into your reply as it is, so the image shows:\n")
    text += embed_line(path, done["prompt"])
    if refs:
        text += pick("\nNếu ảnh mẫu có người thật, hãy nhắc chủ: cần người đó đồng ý, và khi đăng phải ghi rõ là ảnh AI.",
                     "\nIf a sample shows a real person, remind the owner: that person must agree, and the image must be "
                     "labelled as AI-made when posted.")
    return text
