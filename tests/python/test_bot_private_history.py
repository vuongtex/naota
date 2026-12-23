"""A bot keeps 30 messages of a private chat in mind, and that memory comes back after a restart.

    python tests/run.py bot_private_history      (offline)

Reported by the owner on 12/11/2026: the Zalo bot answered customers with far too little context. The
code explained it:

  - only the last 20 messages (10 exchanges) of a private chat were kept, with a hard cut;
  - they were kept in RAM only, so every server restart (and every update restarts) wiped them, and
    unlike the owner's Telegram chat nothing loaded them again: a regular customer was treated as new.

The limit is now 30 messages, plus a character limit for chats with long messages, and the first turn
after a restart rebuilds the private chat from the inbox, which stores every message, including the
replies the owner typed by hand.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import itertools
import os
import sys
import tempfile
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-bot-history-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import _bot_harness as chatbot_runtime  # noqa: E402
import bot_glue  # noqa: E402
import chatbot_store  # noqa: E402
import conversations  # noqa: E402

failures = []


def check(label, passed, detail=''):
    shown = f'  [{detail}]' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + shown)
    if not passed:
        failures.append(label)


STARTED = time.time()
BOT_ID, BOT_PROBLEM = chatbot_store.create_bot(
    {'name': 'Shop bot', 'agent_slug': 'sales', 'brain': 'brain', 'channel': 'zalo', 'muc_quyen': 'suggest'}
)
check('(setup) bot created', bool(BOT_ID) and not BOT_PROBLEM, BOT_PROBLEM)
SHOP_BOT = chatbot_store.get_bot(BOT_ID)
KEPT_MESSAGES = 30
message_numbers = itertools.count(1)


def store(chat, sender, text, mid='', chat_type='private'):
    """Write one message into the inbox, each one a second later than the previous."""
    number = next(message_numbers)
    event = {
        'channel': 'zalo',
        'account_id': BOT_ID,
        'account_name': 'Shop bot',
        'bot_id': BOT_ID,
        'external_chat_id': chat,
        'chat_type': chat_type,
        'chat_title': '',
        'sender_type': sender,
        'sender_id': 'u1' if sender == 'customer' else '',
        'sender_name': 'An',
        'text': text,
        'external_message_id': mid or f'{chat}-{number}',
        'created_at': STARTED - 5000 + number,
    }
    return conversations.ghi_su_kien(event)


def turn_meta(chat, mid='', chat_type='private'):
    return {
        'chat_id': chat,
        'chat_type': chat_type,
        'message_id': mid,
        'user_id': 'u1',
        'user_name': 'An',
        'account_id': BOT_ID,
        '_kenh': 'zalo',
    }


def history(chat, limit, mid='', chat_type='private', bot=SHOP_BOT):
    return chatbot_runtime.private_history(bot, turn_meta(chat, mid, chat_type), limit)


# ----- 1. what private_history rebuilds from the inbox -------------------------------------------


def check_basic_history():
    store('c1', 'customer', 'Shop còn áo size L không?')
    store('c1', 'ai', 'Dạ còn ạ, áo size L màu đen và trắng.')
    store('c1', 'customer', 'Lấy cho mình 2 áo đen')
    store('c1', 'human', 'Shop gửi anh mã giảm 10% nhé')  # typed by the owner in the inbox
    store('c1', 'customer', 'Bao giờ giao hàng?', mid='m-now')  # the message now being answered

    rebuilt = history('c1', 100, 'm-now')
    roles = [item['role'] for item in rebuilt]
    check('history is read back from the inbox', len(rebuilt) == 4, rebuilt)
    check(
        'customer -> user, bot -> assistant, in order',
        roles == ['user', 'assistant', 'user', 'assistant'],
        roles,
    )
    check('what the owner typed by hand is in it', 'mã giảm 10%' in rebuilt[3]['content'], rebuilt)
    check(
        'the message being answered is left out',
        all('Bao giờ giao hàng' not in item['content'] for item in rebuilt),
    )
    without_id = history('c1', 100)
    check(
        'without a message id the last customer message is the one left out',
        without_id == rebuilt,
        without_id,
    )


def check_joined_turns():
    # The bot spoke first here, which cannot be the opening entry of a history.
    store('c2', 'ai', 'Chào anh, shop có thể giúp gì ạ?')
    store('c2', 'customer', 'Cho hỏi')
    store('c2', 'customer', 'giá áo khoác')
    store('c2', 'ai', 'Dạ 350.000đ ạ.')
    store('c2', 'customer', 'ok', mid='m2')
    rebuilt = history('c2', 100, 'm2')
    check(
        'history opens with a customer message', rebuilt and rebuilt[0]['role'] == 'user', rebuilt
    )
    check(
        'two customer messages in a row become one turn',
        len(rebuilt) == 2 and rebuilt[0]['content'].endswith('Cho hỏi\ngiá áo khoác'),
        rebuilt,
    )
    # Whatever the shop said before the customer's first message rides along as a note on that
    # message instead of vanishing (chats opened by staff or by the Page used to look empty).
    check(
        "the bot's opening message is kept as a note on the first customer message",
        'Chào anh, shop có thể giúp gì ạ?' in rebuilt[0]['content'],
        rebuilt,
    )


def check_limits_and_edges():
    for n in range(30):
        store('c3', 'customer', f'hỏi {n}')
        store('c3', 'ai', f'đáp {n}')
    store('c3', 'customer', 'tin đang hỏi', mid='m3')
    newest = history('c3', 100, 'm3')
    check('60 stored messages come back as the newest 30', len(newest) == KEPT_MESSAGES, len(newest))
    check(
        'the newest messages are the ones kept',
        newest[-1] == {'role': 'assistant', 'content': 'đáp 29'},
        newest[-1],
    )
    check('limit 0 gives nothing', history('c3', 0, 'm3') == [])

    # A group already gets its context from `ngu_canh_nhom` on each turn, so no copy here.
    store('g1', 'customer', 'tin trong nhóm', chat_type='group')
    store('g1', 'customer', '@Bot giá?', mid='mg', chat_type='group')
    check('a group chat gets no private history', history('g1', 100, 'mg', 'group') == [])
    check('an unknown chat gives an empty history', history('nobody', 100) == [])
    check('a broken call never raises', chatbot_runtime.private_history(None, None, 100) == [])

    # A zero-width space can hide an instruction; it is removed just like on the live path.
    store('c4', 'customer', 'xin\u200b chào')
    store('c4', 'ai', 'Dạ em nghe')
    store('c4', 'customer', 'hỏi tiếp', mid='m4')
    cleaned = history('c4', 100, 'm4')
    check(
        'hidden characters are stripped',
        cleaned[:1] == [{'role': 'user', 'content': 'xin chào'}],
        cleaned,
    )
    # A customer message nobody answered is part of what is asked now, not a turn of the past.
    store('c5', 'customer', 'xin\u200b chào')
    store('c5', 'customer', 'hỏi tiếp', mid='m5')
    asked = chatbot_runtime.sync_private_history({}, SHOP_BOT, turn_meta('c5', 'm5'), 'hỏi tiếp', 100)
    check(
        'an unanswered message joins the question, cleaned the same way',
        asked == 'xin chào\nhỏi tiếp' and history('c5', 100, 'm5') == [],
        asked,
    )


# ----- 2. a real bot turn after a restart sends that history to the model ------------------------

model_payloads = []


def recording_stream(prov, key, model, messages, reasoning='off'):
    model_payloads.append([dict(item) for item in messages])

    async def events():
        yield {'type': 'text', 'content': 'Dạ mai giao ạ.'}
        yield {'type': 'usage', 'input': 10, 'output': 5}

    return events()


def load_server():
    """Import main (only now, as the inbox checks above must run first) and wire a live bot to it."""
    import main

    async def real_engine(text, meta, progress, *, channel='', bot=None, **kw):
        return await main._tg_answer_engine(
            text, meta, progress, chat_id=meta['chat_id'], sess=bot['_session'], brain='brain',
            mcfg={}, prov='openrouter', kind='api', api_key='k', api_model='m', bot=bot,
        )  # fmt: skip

    chatbot_runtime.wire(
        answer=real_engine,
        brain_root=lambda brain: tempfile.gettempdir(),
        read_agent=lambda brain, slug: ({'name': 'Sales', 'role': 'Sells clothes.'}, 'Be brief.'),
        session=main._tg_session,
        session_undo=main._manual_session_undo,
    )
    # A narrow bot turn begins with the clock line; pin it so the expected text below is fixed.
    main.context_compiler.dong_ho_ngan = lambda *args, **kwargs: '[CLOCK]'
    main._api_stream = recording_stream
    return main


def session_of(server, chat):
    return server._tg_session(bot_glue.session_key(BOT_ID, chat))


def bot_turn(chat, text, mid=''):
    return asyncio.run(chatbot_runtime._make_answer_fn(BOT_ID)(text, turn_meta(chat, mid)))


def check_turn_after_restart(server):
    # Nothing in RAM for this chat is exactly what a restart leaves.
    session = session_of(server, 'c1')
    check('(setup) nothing in RAM yet', not session.get('bot'), session.get('bot'))
    out = bot_turn('c1', 'Bao giờ giao hàng?', 'm-now')
    check('the turn answers', isinstance(out, dict) and out.get('text'), out)
    payload = model_payloads[-1]
    chat_texts = [item['content'] for item in payload if item['role'] != 'system']
    check(
        'after a restart the model gets the earlier messages of the chat',
        any('size L không' in text for text in chat_texts)
        and any('mã giảm 10%' in text for text in chat_texts),
        chat_texts,
    )
    # On a narrow bot the customer's words also carry a label under the clock line.
    expected_last = '[CLOCK]\n' + chatbot_runtime.customer_label() + '\nBao giờ giao hàng?'
    check(
        'the question is sent once, last (behind the clock line)',
        chat_texts[-1] == expected_last
        and sum('Bao giờ giao hàng?' in text for text in chat_texts) == 1,
        chat_texts,
    )
    stored = session.get('bot') or []
    check(
        "the stored history keeps the customer's own words, no clock",
        not any('[CLOCK]' in str(item.get('content')) for item in stored),
        session.get('bot'),
    )
    check(
        "the first message after the system prompt is the customer's",
        payload[1]['role'] == 'user',
        payload[1],
    )

    bot_turn('c1', 'Cảm ơn shop', 'm-next')
    asked = [item['content'] for item in model_payloads[-1] if item['role'] != 'system']
    check(
        'the next turn holds the one before it, question and reply once each',
        sum('Bao giờ giao hàng?' in text for text in asked) == 1
        and sum('Dạ mai giao ạ.' in text for text in asked) == 1
        and asked[-1].endswith('Cảm ơn shop'),
        asked,
    )

    bot_turn('c3', 'tin đang hỏi', 'm3')
    sent = [item for item in model_payloads[-1] if item['role'] != 'system']
    check(
        'a long chat sends the 30 newest messages and the question',
        len(sent) == KEPT_MESSAGES + 1 and sent[-2]['content'] == 'đáp 29',
        len(sent),
    )


def check_draft_leaves_nothing(server):
    # An inbox "Suggest a reply" draft must leave no trace: the next real turn starts from the inbox,
    # which never saw the draft.
    def suggest(chat, mid):
        row = {'sender_type': 'customer', 'text': 'ok', 'sender_id': 'u1', 'sender_name': 'An',
               'external_message_id': mid, 'created_at': STARTED}  # fmt: skip
        conversation = {'id': 1, 'bot_id': BOT_ID, 'channel': 'zalo', 'channel_account_id': 'zalo:' + BOT_ID,
                        'external_chat_id': chat, 'chat_type': 'private', 'title': ''}  # fmt: skip
        return asyncio.run(chatbot_runtime.manual_answer(conversation, [row], draft=True))

    check('nothing in RAM yet for this chat', not session_of(server, 'c2').get('bot'))
    out = suggest('c2', 'm2')
    drafted = [item['content'] for item in model_payloads[-1] if item['role'] != 'system']
    check(
        'the draft turn read the chat',
        out.get('ok') and any('giá áo khoác' in text for text in drafted),
        (out, drafted),
    )
    after = session_of(server, 'c2').get('bot')
    check('a draft leaves the RAM memory as empty as it was', not after, after)
    bot_turn('c2', 'ok', 'm2')
    asked = [item['content'] for item in model_payloads[-1] if item['role'] != 'system']
    check(
        'the real turn after a draft reads the chat, without the draft',
        any('giá áo khoác' in text for text in asked)
        and not any('Dạ mai giao ạ.' in text for text in asked),
        asked,
    )

    loaded = [dict(item) for item in session_of(server, 'c1')['bot']]
    suggest('c1', 'm-next')
    check(
        'a draft keeps a memory that was there before it',
        bool(loaded) and session_of(server, 'c1')['bot'] == loaded,
        session_of(server, 'c1')['bot'],
    )

    # Forgetting a chat (a customer's data was deleted) goes back to "not loaded".
    server._manual_session_undo(bot_glue.session_key(BOT_ID, 'c1'), 0)
    gone = session_of(server, 'c1')
    check(
        'forgetting a chat leaves no words of it in RAM',
        gone.get('bot') is None and not any(key.startswith('_bot') for key in gone),
        gone,
    )


# ----- 3. trimming: message limit, character limit, never an assistant first ---------------------


def alternating(count, content):
    return [
        {'role': 'user' if n % 2 == 0 else 'assistant', 'content': content(n)} for n in range(count)
    ]


def characters(history):
    return sum(len(item['content']) for item in history)


def check_trimming():
    """The memory of a group, which lives in RAM and is shortened after each turn."""
    trimmed = alternating(131, lambda n: f'm{n}')
    bot_glue.shorten_history(trimmed)
    check(
        'more messages than the ceiling are cut to it', len(trimmed) <= KEPT_MESSAGES, len(trimmed)
    )
    check('the newest message stays', trimmed[-1]['content'] == 'm130', trimmed[-1])
    check(
        'the cut never leaves an assistant message first', trimmed[0]['role'] == 'user', trimmed[0]
    )

    long_messages = alternating(40, lambda n: f'{n}:' + 'x' * 8000)
    bot_glue.shorten_history(long_messages)
    check(
        'very long messages are cut by characters, oldest first',
        0 < characters(long_messages) <= 60_000 and long_messages[-1]['content'].startswith('39:'),
        characters(long_messages),
    )
    short_messages = alternating(KEPT_MESSAGES, lambda n: f'{n}:' + 'x' * 400)
    before = [dict(item) for item in short_messages]
    bot_glue.shorten_history(short_messages)
    check(
        'a normal chat of short messages is NOT cut by the character ceiling',
        short_messages == before,
    )
    oversized = [{'role': 'user', 'content': 'y' * 60_005}]
    bot_glue.shorten_history(oversized)
    check(
        'the message being answered is never dropped, however long',
        len(oversized) == 1 and len(oversized[0]['content']) == 60_005,
    )


def run():
    check_basic_history()
    check_joined_turns()
    check_limits_and_edges()
    server = load_server()
    check_turn_after_restart(server)
    check_draft_leaves_nothing(server)
    check_trimming()
    if failures:
        print(f'\nFAIL {len(failures)}: ' + ', '.join(failures))
        sys.exit(1)
    print('\nOK - test_bot_private_history: all pass')


if __name__ == '__main__':
    run()
