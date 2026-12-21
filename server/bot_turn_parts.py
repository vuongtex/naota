"""The parts every dedicated bot turn is built from, whatever its permission level.

A bot that answers strangers runs at Read only (no tools) or at Write / Full (tools allowed). The
two paths differ in that one respect, so history, path pinning on the saving page, reading the
model's stream, usage billing, photos and trimming are written once here. That way billing
(`usage_store.record`) cannot go missing on one of the paths without anyone noticing.

Photos get special care. A model that can see gets them inline. A brain with no way to take
images, or a model that refuses them, gets a description from another connected brain
(borrowed_eyes.py). If nobody can look, the model is told plainly that a photo came which it
cannot see, so it never pretends otherwise.

Also here: packaging a reply for the channel (tap buttons).

main.py keeps the turn bodies themselves (`_bot_tra_loi`, `_bot_prepare_photos`), the answer
cleaner, the need-human note and the two helpers that pick and run a borrowed look at a photo,
and imports the rest back under their old names. What it lends is in `BotTurnDeps`; each field is a
wrapper resolved in main at call time, so a test that patches `main.<name>` still reaches here.
"""

import sys
from typing import Any, Callable, NamedTuple

import borrowed_eyes
import channel_context
import chatbot_runtime
import context_runtime
import customer_avatar
import openai_oauth
import turn_lead_in
import usage_store
import vision_input


class BotTurnDeps(NamedTuple):
    """What main.py lends this module."""

    context_runtime: Callable[[], Any]
    # kept in main.py, which still owns the modules they use
    need_human: Callable[[Any, Any], Any]
    clean_answer: Callable[..., str]
    # three helpers below are patched by tests under their main.py names, so calls between them
    # go back through main
    describe_photos: Callable[..., Any]
    vision_helpers: Callable[..., list]
    vision_stream: Callable[..., Any]


_deps: BotTurnDeps = None


def wire(deps: BotTurnDeps) -> None:
    global _deps
    _deps = deps


class _LiveContextRuntime:
    """Stands for main's `_CONTEXT_RUNTIME`. Tests swap that object, so every attribute is read
    from whichever one main holds at the moment."""

    def __getattr__(self, name):
        return getattr(_deps.context_runtime(), name)


_CONTEXT_RUNTIME = _LiveContextRuntime()


# ---- Packaging a reply -----------------------------------------------------------------------

def attach_buttons(reply, raw, bot=None):
    """Add the tap buttons of the raw answer (its NAOTA_ASK or NAOTA_CARD block) to the reply.

    Only the owner's Telegram draws them (`_tg_owner_answer`); other channels skip the key and
    keep the numbered list. A dedicated bot gets no buttons, since customer chats are out of
    scope, and carries the need-human note instead."""
    if bot:
        return _deps.need_human(reply, raw)
    buttons = channel_context.reply_buttons(raw)
    if buttons and isinstance(reply, dict):
        reply['buttons'] = buttons
    return reply


# ---- History -------------------------------------------------------------------------------------

# How many messages of one chat a bot remembers, the customer's and its own both counted. A hard
# cut and no summary, because a summary costs another model call and a bot talking to strangers
# has to stay quick and cheap. The owner raised it from 20 to 30 on 2026-11-12 after finding the
# answers thin; 30 is also what a group gets (`chatbot_runtime.NGU_CANH_TIN`). Older lines are
# mostly small talk, and what matters in them belongs in the customer profile. The character
# ceiling protects chats full of pasted documents, where even 30 messages could overflow the
# model's context and break every turn.
BOT_HISTORY_MAX_MESSAGES = 30
BOT_HISTORY_MAX_CHARS = 60_000

# The tool allowlist of a bot that has to run through a CLI: one name no tool has. An empty list
# would do the opposite, because `claude_sdk_engine` reads [] as "no allowlist" and then runs
# with bypassPermissions. A bogus name keeps can_use_tool in charge, and it refuses every tool.
NO_TOOL_ALLOWLIST = ['__naota_bot_khong_tool__']


def bot_history(sess):
    if sess.get('bot') is None:
        sess['bot'] = []
    return sess['bot']


def trim_bot_history(history):
    """Cut `history` in place to both ceilings, oldest first. The newest message always stays,
    and the list never opens on an assistant message, which some providers refuse."""
    extra = len(history) - BOT_HISTORY_MAX_MESSAGES
    if extra > 0:
        del history[:extra]
    total = sum(len(str(item.get('content') or '')) for item in history)
    while len(history) > 1 and total > BOT_HISTORY_MAX_CHARS:
        total -= len(str(history.pop(0).get('content') or ''))
    while len(history) > 1 and history[0].get('role') == 'assistant':
        history.pop(0)


def pin_bot_path(runtime_trace, prov, api_model, messages, tools=()):
    """File this turn under the "bot" path of the token saving page.

    Unpinned, `pin_execution_path` would count it as the full path, the most expensive one, when
    a bot turn is the cheapest there is (no CLAUDE.md, no MEMORY.md)."""
    if not runtime_trace:
        return
    model = api_model or '?'
    _CONTEXT_RUNTIME.set_route(runtime_trace, prov, model)
    _CONTEXT_RUNTIME.pin_execution_path(
        runtime_trace, "bot", None, context_runtime.RUNTIME_VERSION, 'bot_chuyen_trach')
    _CONTEXT_RUNTIME.observe_payload(
        runtime_trace, messages, list(tools or []), provider=prov, model=model)


async def read_bot_stream(stream, *, progress, runtime_trace, prov, api_model):
    """Read ONE bot stream to its end and return (text, [errors]), recording usage and reporting
    progress on the way. The history is not touched.

    An error does not end the loop: one failing tool should not sink the turn, and the stream
    usually still closes with an answer, just as on the owner's chat path."""
    errors = []
    model = api_model or '?'
    text = turn_lead_in.TurnText()   # what is written before a tool call never reaches a customer
    writing = False
    try:
        async for event in stream:
            kind = event.get('type')
            if kind == 'usage':
                used_in, used_out = event.get('input', 0), event.get('output', 0)
                usage_store.record(prov, model, used_in, used_out)
                _CONTEXT_RUNTIME.record_usage(runtime_trace, used_in, used_out)
            elif kind == 'text':
                if not writing:
                    writing = True
                    await progress('✍ Đang soạn câu trả lời…')
                text.add(event.get('content') or '')
            elif kind == 'tool_call':
                text.step()
                await progress(f"⚙ Đang dùng công cụ: {event.get('name', '')}")
            elif kind == 'meta':
                model = event.get('model') or model
            elif kind == 'error':
                errors.append(str(event.get('content') or 'lỗi không rõ'))
    except Exception as exc:
        print(f'[bot {prov}] {type(exc).__name__}: {exc}', file=sys.stderr)
        errors.append(str(exc))
    return _deps.clean_answer(text.answer(), errors, prov, model), errors


def finish_bot_reply(answer, history):
    """Close a bot turn that has an answer: keep it, trim, and package the reply."""
    history.append({'role': 'assistant', 'content': answer})
    # Trimmed after the append, or every turn would overshoot the ceiling by one message.
    trim_bot_history(history)
    reply = {'text': channel_context.strip_control_blocks(answer), 'files': []}
    return _deps.need_human(reply, answer)


# The old fallback for a 401 on an unreadable OAuth token is gone: Claude Code plans run through
# the `claude` binary from the API stream itself, so falling back to the same engine meant nothing.


# ---- Photos from the customer ----------------------------------------------------------------

def unseen_photo_warning(prov) -> str:
    """The bot log line for a bot brain that cannot take photos at all (Antigravity, Grok Build)."""
    return ('Bot không xem được ảnh khách gửi: bộ não ' + str(prov) + ' của bot không nhận ảnh. '
            'Đổi model của bot sang Claude, ChatGPT hoặc một model API nhìn được ảnh.')


def attach_photos(messages, prov, text, images):
    """Put the customer's photos on the last user message of the turn.

    Returns (messages to send, True when real images went along). The bot's own model looks at
    them when it can. With no image path at all, or files that cannot be read, the model gets the
    honest "a photo you cannot see" label instead; describing it through another brain is the
    caller's next step. The history keeps plain text either way."""
    if not images:
        return messages, False
    parts = vision_input.user_parts(text, images) if vision_input.supported(prov) else None
    content = parts if parts else chatbot_runtime._KEM_ANH + str(text or '')
    return messages[:-1] + [{'role': 'user', 'content': content}], bool(parts)


def shrunk_photo_retry(outgoing, has_image, answer, errors, prov, chat_id):
    """Messages to send again with smaller photos, or None.

    Only for a photo turn that got no answer and an error saying the request was too large. That
    model can see photos, so asking another brain to look would waste a model and wrongly warn
    the owner that the bot takes no images."""
    if answer or not has_image or not errors:
        return None
    first_error = errors[0]
    if not vision_input.is_size_error(first_error):
        return None
    smaller, did_shrink = vision_input.shrink_images(outgoing, first_error)
    if not did_shrink:
        return None
    print(f'[bot {prov} chat {chat_id}] customer photo too large, retrying it smaller: '
          f'{str(first_error)[:200]}', file=sys.stderr)
    return smaller


def drop_photos(messages, text):
    """The resend for a model that refuses images (text only models on Groq, Ollama and the
    like): the photos are gone and the honest label takes their place. main.py knows it as
    `_bot_bo_anh(messages, text)`."""
    label = chatbot_runtime._KEM_ANH + str(text or '')
    return messages[:-1] + [{'role': 'user', 'content': label}]


async def describe_photos(images, text, prov, api_model, chat_id=''):
    """Ask another connected brain to describe the customer's photos.

    Returns (description, who described it, why nobody could)."""
    helpers = _deps.vision_helpers(prov, api_model)
    try:
        looked = await borrowed_eyes.describe(list(images or []), text, helpers,
                                              _deps.vision_stream)
    except Exception as exc:  # noqa: BLE001 - a failed look must never cost the customer a reply
        looked = {'ok': False, 'errors': [f'{type(exc).__name__}: {exc}']}
    where = f'[bot {prov} chat {chat_id}]'
    if looked.get('ok'):
        print(f"{where} customer photo described by {looked.get('who')}", file=sys.stderr)
        return looked['text'], looked.get('who') or '', ''
    why = '; '.join(looked.get('errors') or [])[:300]
    print(f'{where} no other brain could look at the photo: {why}', file=sys.stderr)
    return '', '', why


async def avatar_look(path):
    """One look at a customer's profile picture for customer_avatar.py, by the brains allowed to
    look at customer photos (borrowed_eyes order: main brain, ChatGPT plan, Claude Code)."""
    return await borrowed_eyes.ask(
        [path], customer_avatar.INSTRUCTIONS, customer_avatar.PROMPT_ASK,
        _deps.vision_helpers('', ''), _deps.vision_stream,
        timeout_s=customer_avatar.LOOK_TIMEOUT_S, max_chars=200)


async def avatar_profile(row):
    """The platform profile of whoever is in a chat (the inbox "View profile"), read for its
    `picture` link. {} when the channel offers no profile capabilities."""
    import conversation_actions
    if 'profile' not in conversation_actions.capabilities(row):
        return {}
    return await conversation_actions.profile(row)


async def borrow_eyes(messages, history, text, images, prov, api_model, chat_id, reason,
                      clock=''):
    """The bot's model cannot see this turn's photos, so another brain describes them.

    Returns (messages to send, warning for the bot card). With a description, the last user
    message of the turn carries it in place of the photos and the history keeps a short form.
    Without one the honest label goes out, and the warning says both why the bot could not see
    and why no helper could."""
    described, _who, failure = await _deps.describe_photos(images, text, prov, api_model, chat_id)
    # The clock line belongs to this turn only; the history keeps the customer's own `text`.
    words = with_clock(clock, text)
    if not described:
        warning = f'{reason} Không bộ não nào khác xem hộ được: {failure}'[:400]
        return drop_photos(messages, words), warning
    count = len(images)
    if history:
        short = borrowed_eyes.history_text(text, described, count)
        history[-1] = {'role': 'user', 'content': short}
    last = {'role': 'user', 'content': borrowed_eyes.turn_text(words, described, count)}
    return messages[:-1] + [last], ''


# ---- Building the turn -----------------------------------------------------------------------

def history_line(text, images):
    """The user line the history keeps: the text, plus a note when photos came with it. Photos
    are not sent again on later turns (tokens), yet the model still knows one was sent when the
    customer asks about "the shirt in that photo"."""
    if not images:
        return text
    return f'{text}\n(khách gửi kèm {len(images)} ảnh ở tin này)'


def with_clock(clock, text):
    """`text` with the clock line in front of it, or `text` itself when there is no clock."""
    return clock + '\n' + str(text or '') if clock else text


def turn_messages(history, text, images):
    """The history as this turn sends it, its last message replaced by `text`.

    The model sees the clock line while the stored history keeps the customer's words:
    sync_private_history compares stored turns with the inbox, and a stored clock would make the
    same question look new next time."""
    if not history:
        return []
    return history[:-1] + [{'role': 'user', 'content': history_line(text, images)}]


def turn_setup(sess, sysprompt, text, images, clock):
    """Start a bot turn: keep the customer's line and build what goes to the model.

    Returns (history, messages, words), `words` being `text` behind the clock line while the
    history keeps it plain. The system prompt is new every turn because the documents looked up
    for it change with each question."""
    history = bot_history(sess)
    history.append({'role': 'user', 'content': history_line(text, images)})
    trim_bot_history(history)
    words = with_clock(clock, text)
    messages = [{'role': 'system', 'content': sysprompt}]
    messages.extend(turn_messages(history, words, images))
    return history, messages, words


async def describe_refused_photos(messages, history, plain, images, prov, api_model, chat_id,
                                  errors, clock):
    """The model took the photos but answered nothing, or failed: let another brain look, then
    try again.

    Returns (messages to send again, warning). The warning quotes the model's own error; filing
    it as a bare "refused the photo" once left nobody able to tell what the model had said."""
    root_error = (errors[0] if errors else 'không trả lời gì')[:200]
    print(f"[bot {prov} chat {chat_id}] model rejected the photo ({root_error}), "
          "borrowing another brain's eyes", file=sys.stderr)
    model = api_model or prov
    reason = ('Bot không xem được ảnh khách gửi: '
              f'model {model} không nhận ảnh (lỗi gốc: {root_error}).')
    outgoing, warning = await borrow_eyes(messages, history, plain, images, prov, api_model,
                                          chat_id, reason, clock=clock)
    if not warning:
        warning = (f'Model {model} của bot không nhận ảnh (lỗi gốc: {root_error}), '
                   'nên một bộ não khác đã xem hộ ảnh.')
    return outgoing, warning


def turn_failure(sess, history, prov, errors) -> str:
    """Wind down a bot turn that produced nothing and return the error for the owner."""
    # A failed turn leaves no question hanging in the history.
    history.pop()
    # Private chats: the question is still unanswered in the inbox and the next turn reads it
    # back from there.
    chatbot_runtime.forget_private_history(sess)
    if prov == 'openai-oauth' and not (openai_oauth.valid_creds() or {}).get('access_token'):
        # This plan has no fallback, so say what to do instead of showing an HTTP code.
        return ('⚠ Chưa đăng nhập được ChatGPT nên bot không gọi được model. '
                'Vào trang Models kết nối lại tài khoản ChatGPT rồi nhắn lại.')
    return '⚠ ' + (errors[0] if errors else 'Không nhận được nội dung nào.')
