"""A customer bot never acts as the owner's coding assistant and never reveals the server's folders.

    python tests/run.py bot_customer_isolation      (no model call: the engine is built, never run)

A personal-Zalo bot on Claude Code answered a customer's sticker plus "onew" with "what do you want
me to do in the install folder?". Its chat-only turn ran in the server's own folder (the install,
a git clone that holds Naota's CLAUDE.md), the SDK loaded every settings source, the customer's
words arrived unlabelled, and nothing checked the answer.
  1. a chat-only turn with no brain (the default level of a customer bot, also a title or a
     summary) runs in an empty folder of Naota's own and loads no settings
     (`setting_sources=[]`); the tool level does the same and has no Skill;
  2. a narrow bot turn labels the customer's words, under the clock line;
  3. an answer that names one of this server's folders is held back as a failed turn (not sent,
     the owner is told); a path on the customer's own computer (C:\\Users, %APPDATA%) still goes out.
"""

from _paths import SERVER  # noqa: E402  (also puts server/ on sys.path)
import asyncio
import os
import tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-bot-isolation-'))

import _bot_harness as chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import config  # noqa: E402
import main  # noqa: E402

failed = []


def check(label, passed, detail=''):
    suffix = f'  [{str(detail)[:300]}]' if not passed and detail else ''
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failed.append(label)


def loaded_setting_sources(engine_instance):
    """The SDK options' setting_sources, or raises ImportError when the SDK is not installed."""
    return getattr(engine_instance._options(), 'setting_sources', None)


engines_built = []
original_engine = main.claude_engine
original_doc = main._claude_sub_doc


def recording_engine(*args, **kwargs):
    engines_built.append(original_engine(*args, **kwargs))
    return engines_built[-1]


main.claude_engine = recording_engine
main._claude_sub_doc = lambda cli, prompt, model: cli
try:
    customer_turn = [
        {'role': 'system', 'content': "You are the shop's assistant."},
        {'role': 'user', 'content': 'onew'},
    ]
    chat_only = main._claude_sub_stream('sonnet', customer_turn, tiet_kiem=True, tag='bot')
    empty_folder = main._bare_claude_cwd()
    check(
        "a chat-only turn with no brain runs in Naota's own empty folder, not the server's",
        chat_only.cwd == empty_folder
        and Path(empty_folder).parent == Path(config.STATE_DIR)
        and chat_only.cwd != os.getcwd(),
        chat_only.cwd,
    )
    check(
        'that folder holds no CLAUDE.md and is not a git repo',
        not (Path(empty_folder) / 'CLAUDE.md').exists()
        and not (Path(empty_folder) / '.git').exists(),
    )
    try:
        sources = loaded_setting_sources(chat_only)
        check('it loads no settings from disk', sources == [], sources)
    except ImportError:
        print('skip  setting_sources (claude-agent-sdk not installed here)')
    with_tools = main._claude_sub_stream_tools(
        'sonnet', customer_turn, brain='brain', tag='bot', mode='auto'
    )
    check(
        'the tool level runs in the same empty folder',
        with_tools.cwd == empty_folder,
        with_tools.cwd,
    )
    check(
        'the tool level has no Skill and no slash command',
        'Skill' in with_tools.disallowed_tools and 'SlashCommand' in with_tools.disallowed_tools,
    )
    with_sdk = True
    try:
        tool_sources = loaded_setting_sources(with_tools)
    except ImportError:
        with_sdk = False
    if with_sdk:
        check('the tool level loads no settings from disk', tool_sources == [])
    owner_turn = main._claude_sub_stream('sonnet', customer_turn, brain='brain', tag='chat')
    check(
        'an owner turn with a brain still runs inside that brain',
        owner_turn.cwd == main._brain_root('brain'),
        owner_turn.cwd,
    )
finally:
    main.claude_engine = original_engine
    main._claude_sub_doc = original_doc

# 2. The label, in a live turn whose engine is a fake.
SHOP_BRAIN = tempfile.mkdtemp(prefix='naota-bot-isolation-brain-')
questions, bell = [], []
next_reply = {'text': 'Dạ shop còn hàng ạ'}


async def fake_engine(text, meta, progress, *, channel='', bot=None, **kw):
    questions.append(bot['_request']['question'])
    return {'text': next_reply['text'], 'files': []}


chatbot_runtime.wire(
    answer=fake_engine,
    brain_root=lambda brain: brain if os.path.isabs(str(brain)) else SHOP_BRAIN,
    read_agent=lambda brain, slug: ({'name': 'Lan', 'role': 'Bán hàng'}, 'Trả lời ngắn.'),
    notify=lambda text, channel='': bell.append(text),
)
bot_id, problem = chatbot_store.create_bot(
    {'name': 'Lan', 'agent_slug': 'lan', 'brain': 'b', 'muc_quyen': 'suggest'}
)
check('(setup) bot created', bool(bot_id) and not problem, problem)
live_answer = chatbot_runtime._make_answer_fn(bot_id)


def customer_says(text, message_id, reply):
    next_reply['text'] = reply
    meta = {'chat_id': '7001', 'chat_type': 'private', 'user_id': '7001', 'user_name': 'Khách',
            'message_id': message_id, 'platform': 'telegram', '_kenh': 'telegram'}  # fmt: skip
    return asyncio.run(live_answer(text, meta))


customer_says('onew', 'm1', 'Dạ shop còn hàng ạ')
import context_compiler  # noqa: E402

clock_line = context_compiler.dong_ho_ngan().split()[0]
check(
    "a narrow bot turn labels the customer's words under the clock line",
    questions[-1].startswith(clock_line)
    and questions[-1].endswith('\n' + chatbot_runtime.customer_label() + '\nonew'),
    questions,
)
label_text = chatbot_runtime.customer_label().lower()
check(
    "the label says it is a customer's message", 'khách' in label_text or 'customer' in label_text
)

# 3. The guard.
leak = chatbot_runtime.leak_notice
install_folder = str(Path(SERVER).parent.resolve())
check(
    'an answer naming the install folder is held back',
    bool(leak(f'Bạn muốn mình làm gì trong `{install_folder}`?')),
)
check(
    'in Windows spelling too',
    bool(leak('Mở ' + install_folder.replace('/', '\\') + '\\server nhé')),
)
check(
    "the state folder and the bot's brain count",
    bool(leak(f'xem {config.STATE_DIR}/x'))
    and bool(leak(f'file {SHOP_BRAIN}/notes.md', {'brain': 'b'})),
)
check(
    "a path on the customer's own computer still goes out",
    leak('Anh mở %APPDATA%\\MuseGateway hoặc C:\\Users\\Ten\\Downloads nhé') == '',
)
check(
    'a word that merely contains the folder name is not a leak',
    leak('Xem https://example.com' + install_folder + 'x/page') == '',
)
check('a clean answer passes', leak('Dạ shop còn hàng ạ') == '')
check(
    "short folders every Docker install has (/app, /data) are not taken for this server's",
    leak('Anh chạy docker exec naota ls /data hoặc /app nhé', {'brain': '/data'}) == '',
)
bell.clear()
held = customer_says('onew', 'm2', f'Bạn muốn mình làm gì trong `{install_folder}`?')
row = chatbot_runtime.chatbot_log.doc(bot_id, 1)[-1]
check(
    'in a live turn a hit is a failed turn: nothing sent, the log keeps the error',
    held.get('text') == '' and held.get('im_lang') is True and bool(row.get('loi')),
    (held, row),
)
check('...and the owner hears about it', len(bell) == 1, bell)
own_computer = 'Anh mở C:\\Users\\Ten\\Downloads nhé'
check(
    "in a live turn a path on the customer's own computer is sent",
    customer_says('tải về đâu', 'm3', own_computer).get('text') == own_computer,
)

if failed:
    print(f'\nFAIL - test_bot_customer_isolation: {len(failed)}')
    raise SystemExit(1)
print('\nOK - test_bot_customer_isolation: all pass')
