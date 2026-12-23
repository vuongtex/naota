"""Bundled plugin: pictures through the signed-in ChatGPT plan (OAuth), for every engine.

`naota_generate_image` is described and answered in server/image_tool.py and drawn by the shared
drawer in server/image_host.py, so whichever engine hears "make a picture of ..." can do it.

- min_mode=safe: it writes a file and spends quota, so the suggest level blocks it.
- check_fn: with ChatGPT not connected the tool says how to connect, instead of failing obscurely.

`naota_describe_image` lends eyes to engines that cannot look at a picture themselves: the hub
passes only text and the six API engines send no images, so ChatGPT looks at the image in the
brain and puts it into words (see server/image_vision.py). It only reads: min_mode=readonly."""

import image_host
import image_tool
import image_vision
import openai_oauth

_NOT_CONNECTED = (
    'Chưa kết nối ChatGPT (OAuth). Vào trang Model đăng nhập ChatGPT rồi thử lại - '
    'tạo ảnh dùng chính gói ChatGPT, không cần API key.'
)

_DESCRIBE_DESCRIPTION = (
    'VIEW an image: ChatGPT (the signed-in plan) looks at the real image and describes it in '
    'words, copying any text and numbers verbatim. Use it when you cannot open an image file '
    'yourself (the file-reading tool reads text only). Images: paths inside the brain, or the '
    "path of an image the user just attached in the owner's chat. Params: images (up to 4), "
    'question (what to look for, optional).'
)


def _string_list(description: str) -> dict:
    return {'type': 'array', 'items': {'type': 'string'}, 'description': description}


_DESCRIBE_SCHEMA = {
    'type': 'object',
    'properties': {
        'images': _string_list(
            'Image paths in the brain (e.g. attachments/zalo/abc.jpg) or of an image just '
            'attached in the chat. At most 4.'
        ),
        'question': {
            'type': 'string',
            'description': "What to find in the image (optional), e.g. 'the invoice total'",
        },
    },
    'required': ['images'],
}


def _chatgpt_problem():
    """None when the ChatGPT plan is connected, otherwise the sentence the tool shows instead."""
    try:
        connected = openai_oauth.status().get('connected')
    except Exception as exc:
        return f'Không kiểm tra được kết nối ChatGPT: {exc}'
    return None if connected else _NOT_CONNECTED


def _image_paths(params: dict, *keys: str) -> list:
    """Image paths from the first key that holds any. Engines send either one string or a list,
    and insisting on one shape breaks every so often, so both are taken."""
    found = next((params.get(key) for key in keys if params.get(key)), None) or []
    if isinstance(found, str):
        found = [found]
    return [str(item).strip() for item in found if str(item or '').strip()]


async def _describe(args, call):
    params = args or {}
    paths = _image_paths(params, 'images', 'image', 'path')
    if not paths:
        return "ERROR: thiếu 'images' (đường dẫn ảnh trong brain, vd attachments/abc.jpg)."
    question = str(params.get('question') or '')
    seen = await image_vision.describe_images(paths, question, vault_root=call.vault_root)
    if not seen.get('ok'):
        return 'ERROR: ' + str(seen.get('error') or 'không xem được ảnh')
    return f'ChatGPT đã xem {seen["count"]} ảnh:\n{seen["text"]}'


_draw = image_tool.make_image_handler(image_host.drawer)


# Written here, not handed over from the server: a trial run only accepts functions of the plugin's own files.
async def _generate(args, call):
    return await _draw(args, call)


def _drawing_problem():
    return image_host.drawer.not_ready()


def register(ctx):
    ctx.register_tool(name=image_tool.NAME, description=image_tool.DESCRIPTION, handler=_generate,
                      min_mode='safe', check_fn=_drawing_problem, schema=image_tool.SCHEMA)
    ctx.register_tool(name='naota_describe_image', description=_DESCRIBE_DESCRIPTION, handler=_describe,
                      min_mode='readonly', check_fn=_chatgpt_problem, schema=_DESCRIBE_SCHEMA)
