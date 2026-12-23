"""Slash commands, button menus and agent talk of the owner's Telegram bot (and its Zalo twin).

- The model picker: a provider grid (tick and model count), then a two-column model list with
  paging; `/model ghim` and `/model theo` pin a chat or let it follow the main model.
- The brain picker of one chat session.
- The command table (`/status`, `/reset`, `/usage`, `/plan`...) shared by every owner channel.
- Talking to a partner agent: `@<agent> ...` for one turn, `/agent <name>` for the whole chat.

Whatever lives in main.py is read through ``host`` when it is needed, so a test that patches
``main.<name>`` reaches this module too. main.py hands its globals over in ``configure`` and
imports these functions back under their old names.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

import brain_label
import channel_context
import config as cfgmod
import lenh_he_thong
import localefmt
import muse
import naota_core
import telegram_reply_buttons
import usage_store
from telegram_bot import parse_chat_ids


class MainNames:
    """Attribute view of main.py's globals. Nothing is cached: every access reads the dict again."""

    def __init__(self):
        self.names = {}

    def __getattr__(self, attr):
        table = self.__dict__.get('names') or {}
        if attr not in table:
            raise AttributeError(f'main.py has no {attr!r}')
        return table[attr]


host = MainNames()


def configure(namespace: dict) -> None:
    """Called once by main.py with its own globals()."""
    host.names = namespace


def _settings_model() -> dict:
    return cfgmod.read_settings().get('model', {})


# ================================================================ help and skill pages

HELP_LINES = (
    '🤖 Naota Telegram',
    '',
    'Lệnh:',
    '/status - engine, model, vault, trạng thái',
    '/skills - liệt kê skill',
    '/agents - liệt kê agent + việc đang chạy',
    '/workflows - liệt kê workflow',
    '/model - xem/đổi model: gõ /model để chọn bằng nút (mọi nhà cung cấp đã kết nối), '
    'hoặc /model <tên model>',
    '/model ghim - khoá Telegram vào model đang dùng (web đổi không kéo theo) · '
    '/model theo - bỏ ghim',
    '/brain - xem/đổi brain (vault) cho riêng phiên của bạn (vd /brain hoặc /brain <tên>)',
    '/cli - engine Claude (có MCP/skill)',
    '/or - engine OpenRouter (chat + MCP đa-model)',
    '/retry - gửi lại câu gần nhất',
    '/usage - token và chi phí Naota đã dùng',
    '/tasks - việc nền đang chạy, xếp hàng, bị kẹt',
    '/memory - mục lục bộ nhớ dài hạn của brain',
    '/plan <việc> - chỉ lập kế hoạch, chưa làm gì ra ngoài',
    '/reset - hội thoại mới · /stop - dừng',
    '',
    'Gửi tin thường để hỏi Naota. ChatGPT/Codex và OpenRouter đều dùng được MCP của Naota.',
    'Gõ /tên-skill để gọi skill (cần engine Claude CLI).',
    'Gửi file/ảnh vào đây để Naota đọc. File Naota tạo ra sẽ tự gửi lại cho bạn ở đây.',
)


async def help_text(brain):
    return '\n'.join(HELP_LINES)


async def skills_text(brain):
    try:
        found = host.skills_index(brain) or []
    except Exception:
        found = []
    if not found:
        return 'Vault chưa có skill nào trong skills/.'
    lines = [f"/{item['slug']} - {(item.get('description') or '')[:60]}" for item in found[:30]]
    return '\n'.join(['🧩 Skill có sẵn (gõ /slug để gọi, cần engine Claude CLI):', *lines])


# ================================================================ the model picker
# Provider buttons first (tick and model count), then a two-column model grid paged with
# ◀ 1/N ▶. Lists come live from provider_models() (all of OpenRouter, ChatGPT, Claude API...),
# with the settings catalog when a provider cannot list.

# SHORT labels: PROVIDER_DEFS names are written for the dashboard and run long, while a Telegram
# button must also hold the tick and the count. A provider missing here gets its label cut.
SHORT_LABELS = {
    'anthropic-cli': 'Claude Code',
    'openai-oauth': 'ChatGPT',
    'grok-cli': 'Grok Build',
    'antigravity-cli': 'Antigravity',
    'openrouter': 'OpenRouter',
    'anthropic-api': 'Claude API',
    'openai': 'OpenAI API',
    'gemini': 'Gemini API',
    'groq': 'Groq',
    'deepseek': 'DeepSeek',
    'ollama': 'Ollama',
    'openai-compat': 'OpenAI Compat',
    'anthropic-compat': 'Claude Compat',
    'muse': 'Muse',
}
MODEL_LISTS = {}   # provider -> model ids as last drawn, so a button index still fits when tapped
PAGE_SIZE = 8      # models per page, two columns of four
CLOSE_BUTTON = {'text': '✕ Đóng', 'callback_data': 'mx'}


def menu_providers():
    """(id, label) of every provider in the app's own PROVIDER_DEFS.

    This was once a hand-copied table of five, and it drifted: the dashboard grew to ten
    providers while Telegram kept five, so Antigravity could not be picked from a phone and
    nothing said why. Reading PROVIDER_DEFS lets a new provider appear here on its own."""
    return [(spec['id'], provider_label(spec['id'])) for spec in host.PROVIDER_DEFS]


def provider_label(pid):
    if pid in SHORT_LABELS:
        return SHORT_LABELS[pid]
    long_name = (host._provider_def(pid) or {}).get('label') or pid
    return long_name.split('(')[0].strip()[:20] or pid


def provider_ready(pid, m):
    """Whether the provider can answer now: CLIs always, OAuth once connected, API cards with
    their key (the same "configured" rule as _providers_view)."""
    spec = host._provider_def(pid) or {}
    if spec.get('kind') == 'oauth':
        signed_in = m.get('openai_oauth') or {}
        return bool(signed_in.get('access_token') or signed_in.get('refresh_token'))
    if pid in ('openai-compat', 'anthropic-compat'):
        base = 'openai_compat_base' if pid == 'openai-compat' else 'anthropic_compat_base'
        return bool((m.get(base) or '').strip())
    if pid == muse.PROVIDER:
        return muse.connected(m)
    field = spec.get('key_field')
    return True if field is None else bool(m.get(field))


async def provider_for_model(mid, m):
    """(provider settled on, every candidate) for a model id.

    The provider in use wins when it lists the id too: `/model sonnet` on Claude Code changes
    the model inside that provider, it does not jump to Claude API. When several list it and
    none is in use nothing is guessed, the candidates go back for a question: a wrong guess
    would quietly change how the owner pays (plan or per-call API)."""
    in_use, _ = current_model()
    holders = []
    for pid, _label in menu_providers():
        if not provider_ready(pid, m):
            continue
        listed = MODEL_LISTS.get(pid)
        if listed is None:
            listed = await host._tg_models_for(pid)
        if mid in listed:
            holders.append(pid)
    if in_use in holders:
        return in_use, holders
    return (holders[0] if len(holders) == 1 else None), holders


async def models_for(pid):
    """A provider's model ids (live, cached ten minutes by provider_models), kept as drawn so
    the button indexes match between the menu and the tap."""
    try:
        found = await host.provider_models_index(pid)
        ids = [str(item) for item in (found.get('models') or [])]
    except Exception:
        ids = []
    MODEL_LISTS[pid] = ids
    return ids


def current_model():
    route = host._effective_main(cfgmod.read_settings())
    return route['provider'], route['model'] or 'mặc định'


def button_rows(buttons, width=2):
    """Buttons laid out `width` to a row."""
    return [buttons[at:at + width] for at in range(0, len(buttons), width)]


async def provider_keyboard():
    settings_model = _settings_model()
    in_use, _ = current_model()
    usable = [(pid, label) for pid, label in menu_providers() if provider_ready(pid, settings_model)]
    counts = await asyncio.gather(*(host._tg_models_for(pid) for pid, _ in usable))
    buttons = []
    for (pid, label), ids in zip(usable, counts):
        # A provider listing nothing would open an empty page (a CLI installed but not signed
        # in: `agy models` needs an account). It is hidden, unless it is the one in use, since the
        # owner must always see where they stand.
        if ids or pid == in_use:
            mark = '✓ ' if pid == in_use else ''
            buttons.append({'text': f'{mark}{label} ({len(ids)})', 'callback_data': f'mp:{pid}'})
    return {'inline_keyboard': [*button_rows(buttons), [CLOSE_BUTTON]]}


def _pager(pid, page, pages):
    row = []
    if page > 0:
        row.append({'text': '◀', 'callback_data': f'ml:{pid}:{page - 1}'})
    row.append({'text': f'{page + 1}/{pages}', 'callback_data': 'noop'})
    if page + 1 < pages:
        row.append({'text': '▶', 'callback_data': f'ml:{pid}:{page + 1}'})
    return row


def model_keyboard(pid, page=0):
    ids = MODEL_LISTS.get(pid) or []
    _, chosen = current_model()
    pages = max(1, -(-len(ids) // PAGE_SIZE))
    page = min(max(page, 0), pages - 1)
    start = page * PAGE_SIZE
    buttons = []
    for number, mid in enumerate(ids[start:start + PAGE_SIZE], start=start):
        # OpenRouter ids read vendor/name: the button shows the name, the pick keeps the full id.
        caption = mid.split('/', 1)[-1] if pid == 'openrouter' else mid
        mark = '✓ ' if mid == chosen else ''
        buttons.append({'text': f'{mark}{caption}'[:60], 'callback_data': f'ms:{pid}:{number}'})
    rows = button_rows(buttons)
    if pages > 1:
        rows.append(_pager(pid, page, pages))
    rows.append([{'text': '‹ Provider', 'callback_data': 'mp:back'}, CLOSE_BUTTON])
    return {'inline_keyboard': rows}


def model_list_title(pid):
    total = len(MODEL_LISTS.get(pid) or [])
    tip = ''
    if total > PAGE_SIZE:
        tip = '\nMẹo: gõ /model <id> để chọn nhanh không cần lật trang.'
    return f'⚙️ {provider_label(pid)} - chọn model ({total}):{tip}'


def effective_model(chat_key=''):
    """(provider, model, pinned) that one Telegram chat REALLY runs on. A phone shows no banner
    like the web does, so every place that names the chat's model also says whether it is a pin
    or the main model."""
    pin = host._tg_ghim(_settings_model(), chat_key)
    if pin and host._provider_def(pin['provider']):
        return pin['provider'], pin['model'] or 'mặc định', True
    provider, model = current_model()
    return provider, model, False


def model_header(chat_key=''):
    provider, model, pinned = effective_model(chat_key)
    if pinned:
        pin_note = localefmt.chu(
            '📌 Cuộc trò chuyện này đang GHIM riêng (web đổi không ảnh hưởng). '
            '/model theo để bỏ ghim.\n\n',
            '📌 This chat has its own pin (web changes do not affect it). '
            '/model theo removes it.\n\n')
    else:
        pin_note = localefmt.chu(
            '🔗 Cuộc trò chuyện này đang theo model chính. '
            'Chọn một model bên dưới là ghim riêng cho nó.\n\n',
            '🔗 This chat follows the main model. '
            'Picking a model below pins it to this chat only.\n\n')
    parts = (
        localefmt.chu('⚙️ Cấu hình model\n', '⚙️ Model settings\n'),
        localefmt.chu(f'Hiện tại: {model}\n', f'Current: {model}\n'),
        f'Provider: {provider_label(provider)}\n',
        pin_note,
        localefmt.chu('Chọn provider (chỉ hiện provider đã kết nối):',
                      'Pick a provider (connected ones only):'),
    )
    return ''.join(parts)


# ================================================================ the brain picker of a session

def brain_header(chat_key):
    shown = brain_label.display(host._brain_root(host._tg_brain(chat_key)))
    return ''.join((
        f'🧠 Brain của phiên này: {shown}\n',
        'Chọn brain khác (chỉ đổi cho phiên CỦA BẠN, người khác và dashboard không đổi):'))


def _resolved(path) -> str:
    return str(Path(path).resolve())


def brain_keyboard(brains, chat_key):
    try:
        active = _resolved(host._brain_root(host._tg_brain(chat_key)))
    except Exception:
        active = ''
    rows = []
    # Telegram caps the buttons; past 20 brains the owner types /brain <name>.
    for number, entry in enumerate(brains[:20]):
        try:
            mark = '✓ ' if _resolved(entry['path']) == active else ''
        except Exception:
            mark = ''
        caption = f"{mark}{entry.get('label') or entry['name']} · {entry.get('notes', 0)} note"
        rows.append([{'text': caption, 'callback_data': f'bs:{number}'}])
    rows.append([{'text': '✕ Đóng', 'callback_data': 'bx'}])
    return {'inline_keyboard': rows}


def brain_switched_text(entry) -> str:
    name = entry.get('label') or entry['name']
    return ''.join((f'🧠 Đã chuyển phiên này sang brain: {name}\n',
                    '(hội thoại reset để nạp đúng bộ nhớ/skill của brain mới)'))


PICK_NOTES = {
    'anthropic-cli': 'Claude Code - đầy đủ MCP/skill',
    'openai-oauth': 'ChatGPT qua Codex CLI - có MCP',
    'openrouter': 'OpenRouter - chat + MCP đa-model',
    'anthropic-api': 'Claude API - chat + MCP đa-model',
    'openai': 'OpenAI API - chat + MCP đa-model',
}


def _callback_fields(data, parts):
    """`prefix:...` cut into `parts` fields, the middle ones as text and the last as an int;
    None when the data does not have that shape."""
    fields = data.split(':') if parts > 2 else data.split(':', 1)
    if len(fields) != parts:
        return None
    try:
        return fields[1:-1] + [int(fields[-1])]
    except ValueError:
        return None


async def handle_callback(data, chat=None):
    """{'text', 'reply_markup', 'alert'} for a tap on an inline button, or None.

    `chat` is whoever tapped: a brain pick moves only that person's session, while a model pick
    still changes it for everyone."""
    payload = data or ''
    chat_key = str(chat or 'default')
    if payload.startswith(telegram_reply_buttons.PREFIX):
        return _reply_button_tap(payload, chat)
    if payload == 'mx':
        return {'text': 'Đã đóng bảng chọn model.', 'alert': 'Đã đóng'}
    if payload == 'bx':
        return {'text': 'Đã đóng bảng chọn brain.', 'alert': 'Đã đóng'}
    if payload == 'noop':
        # A page-number button is only a label: answering stops the spinner, nothing redraws.
        return None
    if payload.startswith('bs:'):
        return await _brain_tap(payload, chat_key)
    if payload in ('mp:back', 'model'):
        return {'text': model_header(chat_key), 'reply_markup': await provider_keyboard()}
    if payload.startswith('mp:'):
        return await _provider_tap(payload.split(':', 1)[1])
    if payload.startswith(('ml:', 'ms:')):
        return await _model_tap(payload, chat_key)
    return None


def _reply_button_tap(payload, chat):
    """A reply button under an answer or report: the tap sends its reply, in that chat only."""
    entry = telegram_reply_buttons.take(payload, chat)
    if not entry:
        gone = localefmt.chu('Nút này đã dùng hoặc hết hạn', 'This button was used or has expired')
        return {'alert': gone, 'chosen': ''}
    return {'alert': '', 'chosen': telegram_reply_buttons.chosen_text(entry),
            'as_message': entry['reply']}


async def _brain_tap(payload, chat_key):
    fields = _callback_fields(payload, 2)
    if fields is None:
        return {'alert': 'Dữ liệu nút lỗi'}
    listed = (await asyncio.to_thread(host._list_brains_sync)).get('brains') or []
    slot = fields[0]
    if not 0 <= slot < len(listed):
        return {'alert': 'Danh sách brain đã đổi - gõ /brain lại'}
    target = listed[slot]
    host._tg_set_brain(chat_key, target['path'])
    return {'text': brain_switched_text(target), 'alert': 'Đã đổi brain'}


def _not_connected(pid):
    return {'alert': f'{provider_label(pid)} chưa kết nối - vào dashboard trang Chọn Models'}


async def _provider_tap(pid):
    if pid not in dict(menu_providers()):
        return {'alert': 'Provider không hợp lệ - gõ /model lại'}
    if not provider_ready(pid, _settings_model()):
        return _not_connected(pid)
    await host._tg_models_for(pid)   # refreshed, so page 1 is current
    return {'text': model_list_title(pid), 'reply_markup': model_keyboard(pid, 0)}


async def _model_tap(payload, chat_key):
    fields = _callback_fields(payload, 3)
    if fields is None:
        return {'alert': 'Dữ liệu nút lỗi'}
    pid, number = fields
    if payload.startswith('ml:'):
        # Turning a page: after a restart the cached list is gone, so it is fetched again.
        if pid not in MODEL_LISTS:
            await host._tg_models_for(pid)
        return {'text': model_list_title(pid), 'reply_markup': model_keyboard(pid, number)}
    ids = MODEL_LISTS.get(pid) or []
    if not 0 <= number < len(ids):
        return {'alert': 'Danh sách đã đổi - gõ /model lại'}
    settings = cfgmod.read_settings()
    if not provider_ready(pid, settings['model']):
        return _not_connected(pid)
    # Claude Code wants its aliases (opus, sonnet, haiku, fable) in lower case.
    picked = ids[number].lower() if pid == 'anthropic-cli' else ids[number]
    host._tg_dat_model(settings, pid, picked, chat_key)
    cfgmod.write_settings(settings)
    return {'text': f'✅ {PICK_NOTES.get(pid, pid)}\nModel: {picked}', 'alert': 'Đã đổi model'}


# ================================================================ commands

RESET_WORDS = ('reset', 'new', 'clear')


def forget_session(sess) -> None:
    """Start a chat session over: every engine's native thread is cut (Claude Code, Codex, Grok,
    Antigravity), the API thread and the stored session link are dropped. Resetting only Claude
    Code once left the other threads remembering everything, which /reset is meant to escape."""
    host._tg_ngat_mach(sess)
    sess.update({'or': None, 'last': None, 'sid': None})   # a new chat gets a new stored session
    host._tg_quen_sid(sess)


def status_reply(chat_key, brain):
    provider, model, pinned = effective_model(chat_key)
    if pinned:
        follows = localefmt.chu(' (📌 ghim riêng cho cuộc trò chuyện này)', ' (📌 pinned to this chat)')
    else:
        follows = localefmt.chu(' (theo model chính)', ' (follows the main model)')
    busy = 'có (gửi /stop để dừng)' if host._tg_chat_busy(chat_key) else 'rảnh'
    vault = brain_label.display(host._brain_root(brain))
    lines = ['📊 Trạng thái Naota', f'Provider: {provider}', f'Model: {model}{follows}',
             f'Brain: {vault} (đổi bằng /brain)', f'Phiên: {chat_key} (ngữ cảnh riêng)',
             f'Đang xử lý: {busy}']
    return {'reply': '\n'.join(lines)}


def save_model(settings, provider, model, chat_key, reply):
    host._tg_dat_model(settings, provider, model, chat_key)
    cfgmod.write_settings(settings)
    return {'reply': reply}


def _pin_current(settings, chat_key):
    provider, model, _pinned = effective_model(chat_key)
    if model == 'mặc định':
        model = ''
    label = provider_label(provider)
    return save_model(settings, provider, model, chat_key, localefmt.chu(
        f"📌 Đã ghim cuộc trò chuyện này vào {label}: {model or 'mặc định'}.\n"
        'Đổi model trên web không còn kéo cuộc trò chuyện này theo. /model theo để bỏ ghim.',
        f"📌 This chat is pinned to {label}: {model or 'default'}.\n"
        'Changing the model on the web no longer moves this chat. /model theo removes the pin.'))


def _unpin(settings, chat_key):
    host._tg_dat_model(settings, '', '', chat_key)
    if (settings['model'].get('telegram') or {}).get('provider'):
        # The old shared pin, from settings that were not migrated yet.
        settings['model']['telegram'] = {'provider': '', 'model': ''}
    cfgmod.write_settings(settings)
    route = host._effective_main(settings)
    label = provider_label(route['provider'])
    return {'reply': localefmt.chu(
        f"🔗 Đã bỏ ghim. Cuộc trò chuyện này theo model chính: {label} "
        f"{route['model'] or 'mặc định'}.",
        f"🔗 Pin removed. This chat follows the main model: {label} {route['model'] or 'default'}.")}


async def model_command(arg, chat_key):
    """/model [ghim | theo | <model id>], always for THIS chat only: `ghim` pins what the chat
    runs now so web changes stop moving it, `theo` drops the pin and follows the main model."""
    settings = cfgmod.read_settings()
    section = settings['model']
    wanted = arg.strip()
    word = wanted.lower()
    if word in ('ghim', 'pin'):
        return _pin_current(settings, chat_key)
    if word in ('theo', 'bo-ghim', 'unpin'):
        return _unpin(settings, chat_key)
    if not wanted:
        # Nothing typed after /model: the button menu (provider, then a paged model list).
        return {'reply': model_header(chat_key), 'reply_markup': await provider_keyboard()}
    # The real model lists are asked FIRST, the guessing comes after. The guesses below date
    # from when Telegram knew three providers and now misfile quietly: an Antigravity name
    # (`gemini-3-flash-high`) fell through to the last rule, became a CLAUDE model, and only the
    # next chat turn failed, with nobody knowing why.
    provider, holders = await host._tg_provider_cho_model(wanted, section)
    if provider:
        done = f'✅ {provider_label(provider)}: {wanted}.'
        return save_model(settings, provider, wanted, chat_key, done)
    if len(holders) > 1:
        names = ', '.join(provider_label(pid) for pid in holders)
        return {'reply': f"⚠ '{wanted}' có ở nhiều nhà cung cấp ({names}) nên không đoán "
                         'được ý bạn. Gõ /model rồi chọn bằng nút cho chắc.'}
    # No provider lists it (a broken list, a brand-new name): the old rules. A "/" means
    # OpenRouter, gpt* and *-codex mean ChatGPT, anything else is Claude.
    if "/" in wanted:
        return save_model(settings, 'openrouter', wanted, chat_key,
                          f'✅ OpenRouter model: {wanted}.')
    if host._is_codex_model(wanted):
        if not provider_ready('openai-oauth', section):
            return {'reply': '⚠ Chưa kết nối ChatGPT (OpenAI OAuth) - '
                             'nối ở dashboard trang Chọn Models trước.'}
        return save_model(settings, 'openai-oauth', wanted, chat_key,
                          f'✅ ChatGPT (Codex) model: {wanted}.')
    lowered = wanted.lower()
    return save_model(settings, 'anthropic-cli', lowered, chat_key,
                      f'✅ Model Claude: {lowered}. Nếu CLI chưa hỗ trợ tên này, query sẽ báo lỗi.')


def brain_names(entry) -> list:
    """The lower-case names a brain answers to: its display label (after a rename) and its
    folder name, so the name the owner is used to keeps working."""
    return [name.lower() for name in (entry.get("label") or "", entry["name"]) if name]


async def brain_command(arg, chat_key):
    listed = (await asyncio.to_thread(host._list_brains_sync)).get('brains') or []
    if not listed:
        return {'reply': 'Chưa có brain nào (tạo trong dashboard, bấm tên bộ não rồi chọn Tạo bộ não).'}
    wanted = arg.strip().lower()
    if not wanted:
        return {'reply': brain_header(chat_key), 'reply_markup': brain_keyboard(listed, chat_key)}
    # A whole name first, then part of one, case ignored.
    chosen = next((entry for entry in listed if wanted in brain_names(entry)), None)
    if chosen is None:
        chosen = next((entry for entry in listed
                       if any(wanted in name for name in brain_names(entry))), None)
    if chosen is None:
        offered = ', '.join(entry.get('label') or entry['name'] for entry in listed[:15])
        return {'reply': f"⚠ Không thấy brain '{arg.strip()}'. Có: {offered}"}
    host._tg_set_brain(chat_key, chosen['path'])
    return {'reply': brain_switched_text(chosen)}


def skill_request(cmd, arg, chat):
    """Any other /<slug> calls a skill. A CONTEXT block goes before the person's words, which are
    never rewritten, in the dashboard's shape (chat-slash.js: buildSkillInvocation) so both
    channels say the same. The old text sewed the words into a machine sentence and stored that
    as their message."""
    instruction = 'Hãy dùng skill này để làm việc dưới đây.'
    try:
        known = any((entry or {}).get('slug') == cmd
                    for entry in host.skills_index(host._tg_brain(chat)))
    except Exception:
        known = False
    if not known:
        instruction += ' Brain không có skill tên này thì cứ xử lý yêu cầu bên dưới như bình thường.'
    asked = arg.strip() if arg else f'/{cmd}'
    return {'ask': f'[SKILL: {cmd}\n{instruction}]\n\n{asked}'}


def _claude_command(chat_key):
    settings = cfgmod.read_settings()
    section = settings['model']
    model = (section.get('main') or {}).get('model') or section.get('claude_model') or 'opus'
    done = '✅ Provider: Anthropic (Claude Code) - đầy đủ MCP, hỏi POS/Ads/vault được.'
    return save_model(settings, 'anthropic-cli', model, chat_key, done)


def _openrouter_command(chat_key):
    settings = cfgmod.read_settings()
    if not settings['model'].get('openrouter_key'):
        return {'reply': '⚠ Chưa có OpenRouter key - đặt ở trang Chọn Models trên dashboard trước.'}
    model = settings['model'].get('openrouter_model')
    done = f'✅ Provider: OpenRouter ({model}) - chat + MCP đa-model.'
    return save_model(settings, 'openrouter', model, chat_key, done)


async def _usage_reply():
    credit = None   # optional: Naota's own counts print fine without the OpenRouter balance
    try:
        credit = await host._openrouter_credits(_settings_model() or {})
    except Exception:
        pass
    return {'reply': lenh_he_thong.dinh_dang_muc_dung(usage_store.summary(), credit)}


async def _tasks_reply(brain):
    try:
        board = await asyncio.to_thread(host.tasks_feature.board_view, brain)
    except Exception as error:
        return {'reply': f'⚠ Không đọc được bảng việc: {type(error).__name__}.'}
    return {'reply': lenh_he_thong.dinh_dang_viec(board)}


def _plan_reply(arg):
    # The web shares this instruction block (lenh_he_thong.khoi_ke_hoach). Here it is advice
    # only: a channel turn has no per-turn permission level for the hub to enforce yet.
    job = arg.strip()
    if job:
        return {'ask': lenh_he_thong.khoi_ke_hoach() + job}
    return {'reply': 'Gõ /plan kèm việc cần lên kế hoạch, ví dụ: /plan dọn lại kho hàng '
                     'cuối tháng. Naota chỉ đọc và đề xuất, chưa làm gì ra ngoài.'}


def _agents_reply(brain, chat_key):
    roster = host.agents_index(brain, kem_prompt=False)   # names and roles are all we print
    busy = host._tg_chat_busy(chat_key)
    if not roster:
        return {'reply': 'Chưa có agent nào (tạo ở trang Trợ lý trên dashboard).'}
    lines = [f"• {item.get('name')} - {(item.get('role') or '')[:50]}" for item in roster[:20]]
    running = 'có' if busy else 'không'
    return {'reply': f'🤖 Agents ({len(roster)}):\n' + '\n'.join(lines)
                     + f'\n\nĐang chạy lượt: {running}'}


def _workflows_reply(brain):
    flows = host.workflows_index(brain)
    if not flows:
        return {'reply': 'Chưa có workflow (tạo ở trang Trợ lý trên dashboard).'}
    lines = [f"• {flow.get('name')} ({flow.get('status')})" for flow in flows[:20]]
    return {'reply': '⚡ Workflows:\n' + '\n'.join(lines)
                     + '\n\n(Hiện chạy trên dashboard; chạy qua Telegram sẽ thêm sau.)'}


async def run_command(cmd, arg, chat=None, meta=None):
    """One Telegram command for one chat: {'reply': ...}, {'ask': ...} or None.

    `chat` is the sender; reset, stop, retry and brain touch that person's session only."""
    chat_key = str(chat or 'default')
    brain = host._tg_brain(chat_key)   # every session has its own brain, changed with /brain
    if cmd == 'stop':
        # The tag telegram:<chat> limits the kill to this chat's own Claude process.
        host.cancel_all(f'telegram:{chat_key}')
        return {'reply': '⏹ Đã dừng lệnh đang chạy.'}
    if cmd in RESET_WORDS:
        # Through `_tg_session`, not `_TG_SESS.get`: after a restart only the stored chat -> sid
        # link exists, and /reset must cut that one. An empty session costs nothing.
        forget_session(host._tg_session(chat_key))
        return {'reply': '🔄 Đã reset hội thoại (chỉ phiên của bạn).'}
    if cmd in ('cli', 'claude'):
        return _claude_command(chat_key)
    if cmd in ('or', 'openrouter'):
        return _openrouter_command(chat_key)
    if cmd in ('help', 'menu', 'start'):
        return {'reply': await help_text(brain)}
    if cmd == 'skills':
        return {'reply': await skills_text(brain)}
    if cmd == 'status':
        return status_reply(chat_key, brain)
    if cmd == 'model':
        return await model_command(arg, chat_key)
    if cmd == 'usage':
        return await _usage_reply()
    if cmd in ('tasks', 'viec'):
        return await _tasks_reply(brain)
    if cmd == 'memory':
        index = await asyncio.to_thread(host._doc_muc_luc_bo_nho, brain, 3000)
        return {'reply': lenh_he_thong.dinh_dang_bo_nho(index['text'])}
    if cmd == 'plan':
        return _plan_reply(arg)
    if cmd == 'agents':
        return _agents_reply(brain, chat_key)
    if cmd == 'workflows':
        return _workflows_reply(brain)
    if cmd == 'retry':
        previous = (host._TG_SESS.get(chat_key) or {}).get('last')
        if not previous:
            return {'reply': 'Chưa có câu nào để gửi lại.'}
        return {'ask': previous}
    if cmd in ('brain', 'vault'):
        return await brain_command(arg, chat_key)
    # Anything else names a skill, and skills need the Claude CLI engine.
    if _settings_model().get('engine') == 'openrouter':
        return {'reply': f'⚠ Skill cần engine Claude CLI. Gửi /cli để đổi, rồi /{cmd} lại.'}
    return skill_request(cmd, arg, chat)


# ================================================================ talking to a partner agent
# Seen in real use: "@TEST-Thẩm định viên ..." sent over Telegram got Naota's answer while the
# partner's run log stayed empty; /agents only listed them. Now, in the OWNER's bot and only in a
# chat on its allow list:
#   - a message opening with `@<agent name or slug>` is one turn of that agent;
#   - `/agent <name>` hands the whole chat to that agent, `/agent off` gives it back to Naota;
#   - `@naota ...` asks Naota once while an agent holds the chat.
# The turn is the CLI agent turn (`_tg_answer(..., agent=...)`): the agent's prompt, model, own
# session, lessons, rules and run log. Customer bot accounts (chatbot_runtime) have their own
# answer and command functions, so none of this reaches them.
AGENT_MAP_PATH = cfgmod.STATE_DIR / 'tg_agent.json'


def load_agent_map() -> dict:
    try:
        if not AGENT_MAP_PATH.exists():
            return {}
        stored = json.loads(AGENT_MAP_PATH.read_text(encoding='utf-8'))
    except Exception:
        return {}
    if not isinstance(stored, dict):
        return {}
    kept = {}
    for chat, pick in stored.items():
        if isinstance(pick, dict) and pick.get('slug') and pick.get('brain'):
            kept[str(chat)] = pick
    return kept


AGENT_MAP = load_agent_map()   # chat -> {"brain": brain root, "slug": agent slug}


def save_agent_map() -> None:
    body = json.dumps(AGENT_MAP, ensure_ascii=False, indent=2)
    try:
        host._atomic_write_text(AGENT_MAP_PATH, body)
    except Exception as error:
        print(f'[tg agent map write] {type(error).__name__}: {error}', file=sys.stderr)


def name_key(s) -> str:
    """How agent names compare: case and diacritics ignored, `-`, `_` and spaces alike, so
    "TEST-Thẩm định viên" and `test-tham-dinh-vien` give the same key."""
    plain = host._fold_accents(str(s or ''))
    return ' '.join(part for part in re.split(r'[\s_\-]+', plain) if part)


def naota_keys() -> frozenset:
    """Keys that mean Naota itself after `@` or `/agent`, not one of the brain's agents."""
    return frozenset({'naota', name_key(naota_core.NAME), name_key(naota_core.SLUG)})


def off_words() -> frozenset:
    """What `/agent ...` accepts to give the chat back to Naota."""
    return frozenset({'off', 'tat', 'huy', 'none', 'stop'}) | naota_keys()


def agent_rows(brain_root) -> list:
    """[{"slug", "name"}] of the brain's agents; `slug` is the REAL file stem (see `_cli_agent`)."""
    rows = []
    try:
        for path in sorted(host._agents_dir(brain_root).glob('*.md')):
            if naota_core.is_core_slug(path.stem):
                continue
            try:
                front, _ = host._read_md(path)
            except Exception:
                front = {}
            rows.append({'slug': path.stem, 'name': str((front or {}).get('name') or path.stem)})
    except Exception as error:
        print(f'[tg agents] {type(error).__name__}: {error}', file=sys.stderr)
    return rows


def rows_named(rows, key) -> list:
    """The rows whose slug or name compares equal to `key`."""
    return [row for row in rows if key in (name_key(row['slug']), name_key(row['name']))]


def find_agents(rows, query) -> list:
    """Agents named exactly `query` (case and diacritics ignored). Never a partial match: two
    partners with similar names must not be swapped by a guess."""
    key = name_key(query)
    if not key:
        return []
    return rows_named(rows, key)


MENTION_WORDS = 8   # the longest agent name, in words, that a mention is tried against


def _skip_self_mention(head, bot_username):
    if not bot_username:
        return head
    pattern = '@' + re.escape(str(bot_username)) + r'(?![A-Za-z0-9_])[\s,:]*'
    found = re.match(pattern, head, re.I)
    return head[found.end():] if found else head


def read_mention(text, rows, bot_username=''):
    """A leading `@<agent>` mention as (kind, hits, rest).

    kind is "" (no mention, `rest` is the text as it came), "agent" (exactly one, `hits[0]`),
    "naota", "ambiguous" (several agents share the name) or "unknown". Names hold spaces, so the
    LONGEST run of words that names an agent wins ("@Writer Pro ..." means "Writer Pro", not
    "Writer"). A leading mention of the bot itself (`@my_bot`, as in groups) is skipped first.
    """
    original = str(text or '')
    head = _skip_self_mention(original.lstrip(), bot_username)
    if len(head) < 2 or head[0] != '@' or not head[1].isalnum():
        return '', [], original
    body = head[1:]
    ends = [word.end() for word in re.finditer(r'\S+', body)][:MENTION_WORDS]
    naota = naota_keys()
    for end in reversed(ends):
        key = name_key(body[:end].rstrip(',.:;!?'))
        hits = rows_named(rows, key)
        if hits or key in naota:
            rest = re.sub(r'^[\s,:;]*(?:-\s+)?', '', body[end:])
            if not hits:
                return 'naota', [], rest
            return ('agent' if len(hits) == 1 else 'ambiguous'), hits, rest
    return 'unknown', [], original


def is_owner_chat(chat) -> bool:
    """True for a chat on the owner bot's allow list. An empty list answers anybody, so it
    allows no agent. The owner's Zalo bot counts too, through its key `zalo:<id>` (an empty
    list there allows nobody)."""
    key = str(chat or '')
    prefix = host.ZALO_CHAT_PREFIX
    settings = cfgmod.read_settings()
    if key.startswith(prefix):
        allowed = parse_chat_ids((settings.get('zalo_bot') or {}).get('chat_id', ''))
        return key[len(prefix):] in allowed
    if not key:
        return False
    return key in parse_chat_ids((settings.get('telegram') or {}).get('chat_id', ''))


def agent_list_text(rows, head='') -> str:
    def line(row):
        if name_key(row['name']) == name_key(row['slug']):
            return f"• {row['name']}"
        return f"• {row['name']} ({row['slug']})"

    hint = localefmt.chu(
        'Gõ @<tên> <câu hỏi> để hỏi một câu, hoặc /agent <tên> để cộng sự đó trả lời cả chat '
        '(/agent off để về Naota).',
        'Type @<name> <question> to ask once, or /agent <name> to let that partner answer the '
        'whole chat (/agent off to go back to Naota).')
    body = '\n'.join(line(row) for row in rows[:30])
    if head:
        return f'{head}\n\n{body}\n\n{hint}'
    return f'{body}\n\n{hint}'


def pinned_agent(chat, root, rows):
    """(row, notice) for the agent picked with /agent in this chat. A pick whose brain changed
    (/brain) or whose agent is gone is dropped, with a notice that Naota answers again."""
    pin = AGENT_MAP.get(str(chat))
    if not pin:
        return None, ''
    row = next((one for one in rows if one['slug'] == pin.get('slug')), None)
    if row is not None and str(pin.get('brain')) == str(root):
        return row, ''
    AGENT_MAP.pop(str(chat), None)
    save_agent_map()
    slug = pin.get('slug')
    return None, localefmt.chu(
        f"(Cộng sự '{slug}' đã chọn không còn trong brain này, Naota trả lời lại từ đây.)",
        f"(The partner '{slug}' picked earlier is not in this brain any more, "
        'Naota answers from here.)')


def _name_only_reply(hit):
    name, slug = hit['name'], hit['slug']
    return localefmt.chu(
        f'Viết câu hỏi ngay sau tên, ví dụ: @{name} <câu hỏi>. '
        f'Muốn {name} trả lời cả chat thì gõ /agent {slug}.',
        f'Write the question right after the name, e.g. @{name} <question>. '
        f'To let {name} answer the whole chat, type /agent {slug}.')


def route_message(chat, text, bot_username='') -> dict:
    """Who answers an owner message: {"agent": {"brain", "slug", "name"} or None, "text": what
    the turn gets, "reply": a direct answer instead of a turn or None, "notice": a lead line}."""
    route = {'agent': None, 'text': text, 'reply': None, 'notice': ''}
    key = str(chat or '')
    if not is_owner_chat(key):
        return route
    root = host._brain_root(host._tg_brain(key))
    rows = agent_rows(root)
    if not rows:
        return route   # nothing to pick, an `@someone` message is just a message to Naota
    kind, hits, rest = read_mention(text, rows, bot_username)
    if kind == '':
        row, route['notice'] = pinned_agent(key, root, rows)
        if row:
            route['agent'] = {'brain': root, **row}
    elif kind == 'naota':
        route['text'] = rest or text
    elif kind == 'unknown':
        route['reply'] = agent_list_text(rows, localefmt.chu(
            'Không thấy cộng sự nào tên như vậy trong brain này. Có:',
            'No partner by that name in this brain. There are:'))
    elif kind == 'ambiguous':
        route['reply'] = agent_list_text(hits, localefmt.chu(
            'Có nhiều cộng sự trùng tên này, gọi bằng mã (slug) cho chắc:',
            'Several partners share that name, call one by its slug:'))
    elif not rest.strip():
        route['reply'] = _name_only_reply(hits[0])
    else:
        route['agent'] = {'brain': root, **hits[0]}
        route['text'] = rest
    return route


def owner_precheck(text, meta):
    """Before a turn starts: a mention that names no agent, or several, is answered with the list
    (no "Naota is working" message, no turn spent on a guess)."""
    info = meta or {}
    route = route_message(info.get('chat_id'), text, info.get('bot_username') or '')
    return {'reply': route['reply']} if route['reply'] else None


async def owner_answer(text, meta=None, progress=None, channel='telegram'):
    """Answer of the OWNER's Telegram bot: `_tg_answer`, handed to an agent when asked. The
    owner's Zalo bot uses it too (`_zalo_answer`, channel "zalo", chat id already prefixed)."""
    info = meta or {}
    chat = str(info.get('chat_id') or '')
    route = route_message(chat, text, info.get('bot_username') or '')
    if route['reply']:
        return {'text': route['reply'], 'files': []}
    partner = route['agent']
    if partner is None:
        out = await host._tg_answer(route['text'], meta, progress, channel=channel)
    else:
        out = await host._tg_answer(route['text'], meta, progress, channel=channel,
                                    agent={'brain': partner['brain'], 'slug': partner['slug']})
        # The agent turn ran in its own session while /retry reads the chat's: the message is
        # stored as written, mention included, so a retry reaches the same agent.
        try:
            host._tg_session(chat)['last'] = text
        except Exception:
            pass
    if not isinstance(out, dict):
        if route['notice']:
            out = route['notice'] + '\n\n' + str(out or '')
        return out
    lead = [route['notice']] if route['notice'] else []
    if partner:
        lead.append(f"🤝 {partner['name']}")
    if lead:
        out['text'] = '\n\n'.join(lead) + '\n\n' + (out.get('text') or '')
    buttons = out.pop('buttons', None)
    keyboard = None
    if buttons and channel == 'telegram':
        keyboard = telegram_reply_buttons.keyboard(chat, buttons)
    if keyboard:
        # Tap buttons replace the numbered list; the stored turn keeps the list as the record.
        out['text'] = channel_context.drop_button_list(out.get('text') or '', buttons)
        out['reply_markup'] = keyboard
    return out


def _agent_state_reply(chat_key, root, rows):
    current, notice = pinned_agent(chat_key, root, rows)
    if current:
        state = localefmt.chu(f"Đang trả lời chat này: {current['name']}.",
                              f"Answering this chat: {current['name']}.")
    else:
        state = localefmt.chu('Đang trả lời chat này: Naota.', 'Answering this chat: Naota.')
    head = '\n'.join(part for part in (notice, state) if part)
    return {'reply': agent_list_text(rows, head)}


async def agent_command(arg, chat_key):
    """/agent [name | off] in the owner's bot."""
    if not is_owner_chat(chat_key):
        return {'reply': localefmt.chu(
            'Chỉ chat nằm trong danh sách cho phép của bot (trang Kênh của tôi) mới chọn được cộng sự.',
            "Only a chat on the bot's allow list (My channels page) can pick a partner.")}
    root = host._brain_root(host._tg_brain(chat_key))
    rows = agent_rows(root)
    wanted = arg.strip()
    if wanted and name_key(wanted) in off_words():
        if AGENT_MAP.pop(chat_key, None):
            save_agent_map()
        return {'reply': localefmt.chu('Naota trả lời chat này như thường.',
                                       'Naota answers this chat as usual.')}
    if not rows:
        return {'reply': localefmt.chu(
            'Brain này chưa có cộng sự nào (tạo ở trang Cộng sự trên dashboard).',
            'This brain has no partner yet (create one on the Partners page).')}
    if not wanted:
        return _agent_state_reply(chat_key, root, rows)
    hits = find_agents(rows, wanted)
    if len(hits) == 1:
        AGENT_MAP[chat_key] = {'brain': str(root), 'slug': hits[0]['slug']}
        save_agent_map()
        name = hits[0]['name']
        return {'reply': localefmt.chu(
            f'🤝 Từ giờ {name} trả lời chat này. '
            'Gõ @naota <câu hỏi> để hỏi Naota một câu, /agent off để về Naota.',
            f'🤝 {name} answers this chat from now on. '
            'Type @naota <question> to ask Naota once, /agent off to go back.')}
    if hits:
        head = localefmt.chu('Có nhiều cộng sự trùng tên này, chọn bằng mã (slug):',
                             'Several partners share that name, pick one by its slug:')
    else:
        head = localefmt.chu(f"Không thấy cộng sự '{wanted}' trong brain này. Có:",
                             f"No partner '{wanted}' in this brain. There are:")
    return {'reply': agent_list_text(hits or rows, head)}


async def owner_command(cmd, arg, chat=None, meta=None):
    """Commands of the OWNER's Telegram bot: `_tg_command` plus /agent. Kept apart because the
    other owner channels share `_tg_command` and have no agent routing; the owner's Zalo bot
    uses this one as well (`_zalo_command`)."""
    chat_key = str(chat or 'default')
    if cmd == 'agent':
        return await agent_command(arg, chat_key)
    result = await host._tg_command(cmd, arg, chat, meta)
    has_reply = isinstance(result, dict) and 'reply' in result
    if cmd in RESET_WORDS:
        # The chat's agent talks live in sessions of their own (`_agent_sess_key`); /reset
        # restarts them as well.
        prefix = chat_key + '@'
        keys = {key for key in [*host._TG_SESS, *host._TG_SID_MAP] if str(key).startswith(prefix)}
        for key in keys:
            forget_session(host._tg_session(key))
    elif cmd in ('agents', 'help', 'menu', 'start') and has_reply:
        result['reply'] += '\n\n' + localefmt.chu(
            '/agent <tên> - chọn cộng sự trả lời chat này (/agent off: về Naota) · '
            '@<tên> <câu hỏi> - hỏi cộng sự một câu',
            '/agent <name> - pick the partner that answers this chat (/agent off: back to Naota) · '
            '@<name> <question> - ask a partner once')
    elif cmd == 'status' and has_reply:
        pin = AGENT_MAP.get(chat_key)
        if pin:
            slug = pin.get('slug')
            result['reply'] += '\n' + localefmt.chu(f'Cộng sự: {slug} (/agent off để về Naota)',
                                                    f'Partner: {slug} (/agent off to go back to Naota)')
    return result


# ================================================================ files sent over Telegram

def inbox_dir(chat=None):
    """Where files sent over Telegram land: inside the sender SESSION's brain (changed with
    /brain, otherwise the default brain), so the agent can read them at once."""
    return str(Path(host._brain_root(host._tg_brain(chat))) / 'inbox' / 'telegram')
