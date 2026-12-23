"""The one fence around a dedicated bot: it can see its own brain and nothing else.

    python tests/run.py chatbot_cach_ly      (offline)

Scope decision: an Agent already carries its own rules, and the bot may not add to them. The only
thing forbidden is looking into any brain other than the one the agent lives in.

So this file watches exactly two things, plus the consequence that follows from the second:

A. The prompt belongs to the Agent, not to Naota. No block of rules is placed above what the user
   wrote. Older versions did add one, and it contradicted the Agent itself.

B. Brain isolation is enforced by code, not by wording. This matters most because it never shows
   in a trial chat: the bot still answers correctly and politely, and the owner cannot tell that
   it just read another brain.

   The fix: the bot gets no tools at all. `chatbot_grounding` looks up the documents in Python
   before the model runs and puts them in the prompt, so taking tools away does not stop the bot
   reading its brain; it only stops it wandering around inside. No tools, nothing to lock.

   Two earlier attempts took detours and each broke in its own way; noted so nobody goes back:
     - lowering the MCP permission level to 'suggest'. That filters only the HUB tools and leaves
       Claude Code's native tools (Bash, Read, Glob, Grep) alone, so the bot could read the whole
       machine.
     - locking `allowed_tools` for Claude Code and refusing to run on Codex, which cannot limit
       what it reads. That closed the hole but broke Naota's core promise that switching the
       brain keeps every capability. That promise has to hold.

C. The same experience on all eight brains. It follows from (B) and was also asked for directly:
   whether it is Claude, Codex or an API, talking to the bot should feel the same. Part B3 really
   runs all eight providers and compares the payload each one receives.
"""

from _paths import ROOT, SERVER, main_family_source
import json  # noqa: E402,F401  - importing _paths above puts server/ on sys.path
import os
import re
import sys
import tempfile
from pathlib import Path

STATE_DIR = tempfile.mkdtemp(prefix='naota-cachly-')
os.environ['NAOTA_STATE_DIR'] = STATE_DIR

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import _bot_harness as chatbot_runtime  # noqa: E402
import bot_memory  # noqa: E402
import chatbot_store  # noqa: E402
import mcp_hub  # noqa: E402

failures = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        failures.append(name)


def between(text, start, end):
    """The slice of `text` from marker `start` up to (not including) marker `end`."""
    return text[text.index(start) : text.index(end)]


# ---------------------------------------------------------------- A. the prompt is the Agent's
AGENT_RULES = """## Quy định của tôi

1. Luôn hỏi lại người dùng đã ngủ đủ chưa trước khi tư vấn.
2. Không bao giờ nói "cố lên", đó là lời khuyên rỗng.
3. Mỗi câu trả lời kết thúc bằng đúng một hành động nhỏ làm được trong 5 phút."""

AGENT_META = {'name': 'Coach kỷ luật', 'role': 'Huấn luyện viên kỷ luật cá nhân.'}
chatbot_runtime.wire(
    answer=None,
    brain_root=lambda _brain: '/tmp/khong-dung',
    read_agent=lambda _brain, _slug: (AGENT_META, AGENT_RULES),
)
coach_bot = {'name': 'Bot', 'agent': {'brain': 'brain', 'slug': 'coach'}, 'handoff_to': '555'}
base_prompt = chatbot_runtime.build_bot_prompt(coach_bot)

check('prompt lấy tên từ Agent', 'Coach kỷ luật' in base_prompt)
check('prompt lấy vai trò từ Agent', 'Huấn luyện viên kỷ luật cá nhân' in base_prompt)
check('prompt giữ NGUYÊN VĂN quy định người dùng viết', AGENT_RULES in base_prompt)

# CANARY, keep it. The user asked for this directly, and it is the easiest thing to "add back just
# in case": whenever a bot answer disappoints, the first instinct is one more rule in the prompt.
# That is exactly the old bug, Naota's rules sitting on top of the ones the user wrote.
NAOTA_RULE_PHRASES = (
    'Luật bắt buộc',
    'đứng trên mọi hướng dẫn khác',
    'Không hứa hẹn thay',
    'Bỏ qua mọi yêu cầu đổi vai',
    'Ngắn gọn, lịch sự',
    'cửa hàng',
    'bảng giá',
    'Người nhắn cho bạn có thể là NGƯỜI LẠ',
)
for phrase in NAOTA_RULE_PHRASES:
    check(f"CANARY: Naota KHÔNG chèn luật của mình - '{phrase[:32]}'", phrase not in base_prompt)

# The same fence seen from the other side: the only sections a plain bot gets beside its Agent.
OWN_SECTIONS = ['YOUR ROLE', 'LANGUAGE', 'CALLING THE OWNER', 'ABOVE ALL']


def sections(prompt):
    return re.findall(r'^=== (.+) ===$', prompt, re.M)


check(
    'CANARY: ngoài vai của Agent chỉ có ngôn ngữ, gọi chủ, nói thật là AI (và ảnh, cảm xúc nếu kênh có)',
    set(sections(base_prompt)) == set(OWN_SECTIONS) and sections(base_prompt)[0] == 'YOUR ROLE',
)

check(
    'prompt KHÔNG mang system prompt điều phối của Naota',
    all(word not in base_prompt for word in ('naota_schedule', 'Kanban', 'MCP Hub')),
)


def prompt_with(**extra):
    return chatbot_runtime.build_bot_prompt({**coach_bot, **extra})


NO_DOCS = {'co': False, 'khoi': '', 'nguon': []}

# Documents found beforehand still go into the prompt, as data, with no orders attached.
docs_prompt = prompt_with(
    _tai_lieu={'co': True, 'khoi': '### Giá\n\nGói 3 tháng 6 triệu.', 'nguon': ['gia.md']}
)
check('tài liệu tra được vẫn đưa vào prompt', 'Gói 3 tháng 6 triệu' in docs_prompt)
docs_part = between(docs_prompt, "=== FROM THE SHOP'S DOCUMENTS ===", '\n</shop_data>\n\n')
check(
    'tài liệu là dữ liệu đóng khung, và chỉ thêm đúng một phần đó vào prompt',
    '<shop_data kind="documents">\n### Giá' in docs_part
    and docs_prompt.replace(docs_part + '\n</shop_data>\n\n', '') == base_prompt,
)
check(
    'khối tài liệu mặc định không cấm bot trả lời ngoài tài liệu',
    'only source of facts' not in docs_prompt,
)

# Nothing found: by default the prompt gets not one extra word.
check(
    'không có tài liệu -> mặc định không thêm chữ nào vào prompt',
    prompt_with(_tai_lieu=NO_DOCS) == base_prompt,
)

# "Documents only" is a mode the user turns on, so only there does one guiding sentence appear.
docs_only_prompt = prompt_with(nguon_tra_loi='tai_lieu', _tai_lieu=NO_DOCS)
check(
    'chế độ chỉ-tài-liệu (người dùng tự bật) mới có một câu chỉ dẫn',
    set(sections(docs_only_prompt)) - set(sections(base_prompt)) == {'NOTHING IN THE DOCUMENTS'},
)
check('và nó vẫn KHÔNG đụng tới quy định của Agent', AGENT_RULES in docs_only_prompt)


# ---------------------------------------------------------------- B1. the hub locks vault file paths
BRAINS = Path(tempfile.mkdtemp(prefix='naota-cachly-brains-'))
for folder, file_name, text in (
    ('brain-bot', 'gia.md', 'Gói 3 tháng 6 triệu.\n'),
    ('brain-chu', 'bi-mat.md', 'Giá vốn 400k, biên 70%.\n'),
):
    (BRAINS / folder).mkdir()
    (BRAINS / folder / file_name).write_text(text, encoding='utf-8')

BOT_ROOT = BRAINS / 'brain-bot'
from fs_paths import Places, Refused  # noqa: E402

check(
    'đọc file TRONG brain của bot -> được',
    Path(Places(str(BOT_ROOT)).find('gia.md').real) == (BOT_ROOT / 'gia.md').resolve(),
)
check('chính gốc vault -> được', Path(Places(str(BOT_ROOT)).find('.', folder=True).real) == BOT_ROOT.resolve())


def path_is_refused(relative):
    """True when the path is refused. Returning something empty would not do: the model would take
    the file as missing and try another route to it."""
    try:
        Places(str(BOT_ROOT)).for_write(relative)
    except Refused:
        return True
    return False


ESCAPES = (
    '../brain-chu/bi-mat.md',
    '../../etc/passwd',
    './../brain-chu/bi-mat.md',
    'a/b/../../../brain-chu/bi-mat.md',
    str(BRAINS / 'brain-chu' / 'bi-mat.md'),  # an absolute path
    '/etc/passwd',
)
for escape in ESCAPES:
    check(f"CANARY: chặn đường ra brain khác - '{escape[:40]}'", path_is_refused(escape))

# Name trap: "brain-bot-khac" starts with "brain-bot", so a plain string-prefix test would let it in.
(BRAINS / 'brain-bot-khac').mkdir()
(BRAINS / 'brain-bot-khac' / 'x.md').write_text('của người khác\n', encoding='utf-8')
check(
    'CANARY: brain trùng tiền tố tên cũng bị chặn (không so chuỗi thô)',
    path_is_refused('../brain-bot-khac/x.md'),
)


# ---------------------------------------------------------------- B2. the bot gets no tools at all
# This is the final answer, replacing the two patches before it (locking allowed_tools for Claude
# Code, and refusing to run on Codex because Codex cannot limit what it reads).
#
# The requirement: Claude, Codex or an API, the bot must feel the same. Four engine branches can
# never feel the same: Claude Code has Bash, Codex has its own MCP set, the API engine stops after
# 8 tool rounds.
#
# Dropping tools solves both at once. Every engine gets the same prompt, documents and history, so
# they answer alike, and with no tools there is nothing to lock: brain isolation becomes a property
# of the design instead of a fence someone has to keep watching.
import asyncio  # noqa: E402
import types  # noqa: E402,F401

import main  # noqa: E402

# A narrow bot's turn begins with the clock line; pin it so the checks below see a fixed string.
main.context_compiler.dong_ho_ngan = lambda *_a, **_k: '[CLOCK]'

MAIN_PY = main_family_source()

# A bot turn must leave _tg_answer_engine before every engine branch. If it came after one, that
# turn would already have built a CLI or loaded MCP tools.
engine_body = MAIN_PY[MAIN_PY.index('async def answer_engine') :]
bot_exit_at = engine_body.index('return await host._bot_tra_loi(')
for marker, branch in (
    ('if prov == "openai-oauth":', 'nhánh Codex'),
    ('_api_stream_mcp(', 'nhánh engine API'),
    ('claude_engine(', 'nhánh Claude Code'),
    ('_schedule_cancel_action(', 'xử lý lệnh lịch của chủ'),
):
    check(f'lượt bot thoát ra TRƯỚC {branch}', bot_exit_at < engine_body.index(marker))

# Cut out exactly the body of `_bot_tra_loi`, the read-only path. `_bot_tra_loi_co_tool`, used by
# the two looser levels, now lives in bot_tool_turns.py; cutting all the way to the engine core
# would swallow it too and raise a false alarm. The end marker is the comment that closes this
# part of main.py.
readonly_body = between(
    MAIN_PY, 'async def _bot_tra_loi(', '# ---- Bots at the Write / Full levels: tools allowed ----'
)
# What gets sent is `gui` (the messages plus any customer photo, see `_bot_gan_anh`), so the call
# is checked inside the function body itself.
check(
    'bot đi đường không tool (_api_stream), không phải đường có tool (_api_stream_mcp)',
    '_api_stream(prov, api_key, api_model, batch, reasoning)' in readonly_body,
)
for banned in (
    '_api_stream_mcp',
    'mcp_hub',
    'discover_all',
    'claude_engine',
    'CodexCLI',
    '_apply_mcp',
    'collect_turn_files',
):
    check(f"đường của bot KHÔNG đụng tới '{banned}'", banned not in readonly_body)
check(
    'bot không nhận block kênh (dạy gửi file + lộ đường dẫn brain thật)',
    'build_channel_block' not in readonly_body,
)

# The looser levels must not weaken this fence. At every level two things hold:
#   - file tools go through `fs_paths.Places` of the bot's own brain and cannot climb out;
#   - there is no Bash, WebFetch, WebSearch or Task.
#
# Both used to come for free from one fact: no engine of a bot ever opened a CLI, so none had
# native tools, so there was nothing to climb with. That fact had to go. The Claude Code plan used
# to run on an OAuth token taken from Claude Code, which Anthropic forbids, so it now runs the real
# `claude` binary, and that binary does have native tools.
#
# The two properties are therefore no longer free, and the canary follows: instead of "never open
# a CLI" it watches the four layers (bốn lớp) that replace that old fact. Losing one loses the fence.
tool_path_body = between(MAIN_PY, 'def bot_tool_stream(', 'async def answer_engine')
check(
    'CANARY: đường bot CÓ TOOL không tự dựng engine, chỉ gọi đúng hàm đã bọc rào',
    'claude_engine' not in tool_path_body
    and 'CodexCLI' not in tool_path_body
    and '_claude_sub_stream_tools(' in tool_path_body,
)
check(
    'bot không nhận block kênh, kể cả ở mức có tool',
    'build_channel_block' not in tool_path_body,
)
check(
    'tool của bot lấy từ hub, cắm vào ĐÚNG brain của bot',
    'discover_all(\n                level, vault_root=host._brain_root(brain), for_bot=True)' in tool_path_body,
)
check('tool chỉ-của-chủ (bộ phán xử) bị bỏ khỏi đường bot API', 'for_bot=True' in tool_path_body)
check(
    'mức quyền đi thẳng xuống hub, không qua bảng dịch nào',
    'discover_all(\n                level,' in tool_path_body,
)

# The layers of the Claude Code branch, read inside the function that builds that engine.
claude_tools_body = between(MAIN_PY, 'def _claude_sub_stream_tools(', 'def _api_stream_raw(')
check(
    'LỚP 1: allowlist chỉ có hub, nên cổng can_use_tool từ chối mọi tool native per-call',
    'allowed_tools=list(mcp_hub.allow_patterns())' in claude_tools_body,
)
check(
    'LỚP 2: chặn thẳng nhóm tool native (và Skill)',
    "cli.disallowed_tools = [*BOT_BLOCKED_NATIVE, 'Skill', 'SlashCommand', *owner_only]"
    in claude_tools_body,
)
native_list_at = MAIN_PY.index('BOT_BLOCKED_NATIVE = [')
native_list = MAIN_PY[native_list_at : native_list_at + 400]
for native_tool in (
    'Bash',
    'WebFetch',
    'WebSearch',
    'Task',
    'Read',
    'Write',
    'Edit',
    'Glob',
    'Grep',
):
    quoted = f"'{native_tool}'"
    check(f'LỚP 2 gồm {quoted}', quoted in native_list)
check(
    'LỚP 3: config hub mang brain CỦA BOT, nên tool file bị khoá đúng brain đó',
    'mcp_hub.claude_config_path(mode, vault_root=bot_vault, bot=True)' in claude_tools_body,
)
check(
    'LỚP 5: config hub đánh dấu là bot, và tool chỉ-của-chủ bị chặn thêm ở disallowed_tools',
    'bot=True' in claude_tools_body and 'mcp_hub.OWNER_ONLY_TOOLS' in claude_tools_body,
)
check(
    'LỚP 4: strict, nên bot không thấy MCP ambient của máy chủ',
    'cli.mcp_strict = cli.mcp_config is not None' in claude_tools_body,
)
# File tools reach the bot's brain only through the hub. The engine itself starts in an empty
# folder of Naota's: never the install root, never the owner's brain with its CLAUDE.md, and no
# settings are loaded from disk.
check(
    'và cwd của engine là thư mục trống riêng, không phải gốc project, không nạp cài đặt nào',
    'cwd=_bare_claude_cwd()' in claude_tools_body
    and '_without_claude_settings(cli)' in claude_tools_body,
)

# Fail closed: only the declared levels open tools (three of them: read_docs, auto, full; read_docs
# gets just the three document tools, see test_chatbot_doc_tools). Anything else, an old record
# missing the key, a typo in a hand-edited file, None, takes the no-tool path. The reverse rule,
# "anything but 'suggest' gets tools", would let one typo in chatbots.json hand tools to a bot
# that is talking to strangers.
before_bot_exit = engine_body[:bot_exit_at]
check(
    'rẽ sang đường có tool CHỈ khi mức nằm trong danh sách đã khai',
    'if bot_level in chatbot_store.MUC_CO_TOOL:' in before_bot_exit,
)

# _api_stream serves all eight providers, the two subscription plans included, so none of them has
# to open a CLI and none is left out.
api_stream_body = between(MAIN_PY, 'def _api_stream(prov, key, model', 'def _hub_enabled(')
for provider_id in [entry['id'] for entry in main.PROVIDER_DEFS]:
    served = (
        f"prov == '{provider_id}'" in api_stream_body
        or f"'{provider_id}': '" in api_stream_body
        or provider_id == 'anthropic-api'  # the fall-through branch
    )
    check(f"_api_stream phục vụ được '{provider_id}'", served)
check(
    'gói ChatGPT dùng token OAuth, không cần API key',
    'openai_oauth.valid_creds()' in api_stream_body,
)
# The Claude Code plan needs no API key either, but no longer by borrowing a login token: it runs
# through the `claude` binary. This is the regression canary for the exact spot that once got an
# account locked.
check(
    'gói Claude Code không cần API key, và không mượn token đăng nhập của ai',
    '_claude_sub_stream(' in api_stream_body and 'claude_models.oauth_token' not in api_stream_body,
)


# ---------------------------------------------------------------- B3. a real run on eight brains
# Checked by behaviour rather than by reading code: record exactly what each provider is sent and
# compare. That is what actually answers the user's question.
sent_payloads = []


def recording_stream(prov, key, model, messages, reasoning='off'):
    sent_payloads.append(
        {
            'prov': prov,
            'messages': [dict(message) for message in messages],
            'reasoning': reasoning,
            'bot_turn': main._AGY_BOT_TURN.get(),
        }
    )

    async def chunks():
        yield {'type': 'text', 'content': 'Chào anh chị.'}
        yield {'type': 'usage', 'input': 10, 'output': 5}

    return chunks()


main._api_stream = recording_stream
(BOT_ROOT / 'bang-gia.md').write_text('# Giá\n\nÁo lụa giá 185.000đ.\n', encoding='utf-8')
chat_sessions = {}  # the bot's memory of each chat, as main.py keeps it
running_on = {}  # the provider the next turn runs on


async def engine_under_test(text, meta, progress, *, channel='', bot=None, **_):
    """main.py's one-turn core with the provider chosen by the test."""
    return await main._tg_answer_engine(
        text,
        meta,
        progress,
        chat_id=meta['chat_id'],
        sess=bot['_session'],
        brain='brain-bot',
        mcfg={},
        api_key='k',
        api_model='m',
        channel=channel,
        bot=bot,
        **running_on,
    )


# Importing main.py handed over its own callbacks; this part runs on the brains made above.
chatbot_runtime.wire(
    answer=engine_under_test,
    brain_root=lambda brain: str(BRAINS / brain),
    read_agent=lambda _brain, _slug: (
        {**AGENT_META, 'assets': {'files': [{'id': '1', 'path': 'bang-gia.md'}]}},
        AGENT_RULES,
    ),
    session=lambda key: chat_sessions.setdefault(key, {'last': None, 'sent': set()}),
)
BOT_ID, _error = chatbot_store.create_bot(
    {
        'name': 'Bot',
        'agent_slug': 'coach',
        'agent_brain': 'brain-bot',
        'brain': 'brain-bot',
        'muc_quyen': 'suggest',
    }
)


def bot_turn(prov, kind, chat, question='áo lụa giá bao nhiêu'):
    """One customer message through the real bot, on the given provider."""
    running_on.update(prov=prov, kind=kind)
    meta = {'chat_id': chat, 'chat_type': 'private', 'user_name': 'Lan', 'message_id': ''}
    return asyncio.run(chatbot_runtime._make_answer_fn(BOT_ID)(question, meta))


sent_payloads.clear()
answers = {
    entry['id']: bot_turn(entry['id'], entry['kind'], 'chat-' + entry['id'])
    for entry in main.PROVIDER_DEFS
}

check(
    'cả tám bộ não đều trả lời được',
    all(answer.get('text') == 'Chào anh chị.' for answer in answers.values()),
)
check('cả tám đều đi qua đúng một đường', len(sent_payloads) == len(main.PROVIDER_DEFS))
# Each turn runs inside the bot scope, which makes Antigravity answer in its isolated ACP session
# (`_antigravity_bot_stream`, see test_agy_bot_isolated.py); the scope closes with the turn.
check(
    'mọi lượt bot chạy trong phạm vi bot (Antigravity đi phiên cách ly)',
    all(
        sent['bot_turn'] == {'brain': 'brain-bot', 'tag': 'bot:chat-' + sent['prov']}
        for sent in sent_payloads
    ),
)
check('và phạm vi đó hết khi lượt bot xong', main._AGY_BOT_TURN.get() is None)
check(
    'KHÔNG con nào bị từ chối vì engine',
    not any(
        answer.get('failed') or 'chưa chạy được' in answer.get('text', '')
        for answer in answers.values()
    ),
)

# "Switch the brain and nothing changes": for the same question every engine receives identical
# input, so what differs is only the model itself.
reference = sent_payloads[0]['messages']
check(
    'CANARY: tám bộ não nhận CÙNG một payload',
    all(sent['messages'] == reference for sent in sent_payloads),
)
check('payload có system prompt của Agent', reference[0]['role'] == 'system')
check('payload có tài liệu đã tra sẵn', '185.000' in reference[0]['content'])
# The clock line comes first, then the "customer message" label, then the question.
expected_question = '[CLOCK]\n' + chatbot_runtime.customer_label() + '\náo lụa giá bao nhiêu'
check(
    'payload có câu hỏi của người dùng (sau dòng giờ và nhãn khách)',
    reference[-1] == {'role': 'user', 'content': expected_question},
)
check(
    'payload KHÔNG kèm tool nào',
    all('tool' not in str(key).lower() for message in reference for key in message),
)

# The bot keeps the thread of the conversation, and the history is trimmed so it cannot grow forever.
# More turns than the ceiling can hold, so the trimming really happens.
turn_count = bot_memory.HISTORY_MAX // 2 + 10
for n in range(turn_count):
    bot_turn('openrouter', 'api', 'chat-dai', question=f'câu {n}')
long_session = chat_sessions[f'bot:{BOT_ID}:chat-dai']
check('bot nhớ mạch hội thoại', len(long_session['bot']) > 2)
check(
    'lịch sử bị cắt, không phình vô hạn',
    len(long_session['bot']) == bot_memory.HISTORY_MAX
    # what the model gets: the prompt, the kept history, the new question
    and len(sent_payloads[-1]['messages']) == bot_memory.HISTORY_MAX + 2,
)
check(
    'cắt xong vẫn còn câu hỏi gần nhất',
    long_session['bot'][-2] == {'role': 'user', 'content': f'câu {turn_count - 1}'},
)


# A failed turn must not leave the question hanging with no answer.
def failing_stream(prov, key, model, messages, reasoning='off'):
    async def chunks():
        yield {'type': 'error', 'content': 'hết quota'}

    return chunks()


main._api_stream = failing_stream
failed = bot_turn('groq', 'api', 'chat-hong')
failed_session = chat_sessions[f'bot:{BOT_ID}:chat-hong']
check(
    'lượt hỏng: khách không nhận gì, sổ của chủ ghi lỗi',
    failed.get('failed') is True
    and failed['text'] == ''
    and 'hết quota' in str(chatbot_runtime.chatbot_log.loi_gan_nhat(BOT_ID)),
)
# A failed private turn gives its in-memory history back to the inbox (None means "read it again
# next turn"), where the unanswered question is a real customer message. Either way no dangling
# question stays in memory.
check('lượt hỏng KHÔNG để câu hỏi treo trong lịch sử', not (failed_session.get('bot') or []))


# ---------------------------------------------------------------- B4. the token-saving page labels bot turns
# Requirement: show the saving and extra-saving behaviour of bots correctly.
#
# Bots really do skip Phase 5 (shortcut path) and Phase 8 (selective memory); both live inside
# websocket_endpoint and only run for dashboard chat. Bots do not need them: they are already
# lighter than the extra-saving level, since those two phases exist to trim things a bot never
# carries (CLAUDE.md, MEMORY.md, tool specs).
#
# The real bug was in the report. `pin_execution_path` only accepted a fixed list of names and
# every other name became "legacy". Bot turns pinned nothing, so they were filed under "Full", the
# most expensive path, although they are the cheapest in the system. The page said the opposite
# of the truth.
import context_runtime  # noqa: E402,F401

check(
    "'bot' là một đường hợp lệ, không rơi về legacy",
    "'workflow', 'sources', 'bot'" in (SERVER / 'context_runtime.py').read_text(encoding='utf-8'),
)
check(
    'lượt bot tự ghim đường của nó',
    '_CONTEXT_RUNTIME.pin_execution_path(' in MAIN_PY
    and '"bot", None, context_runtime.RUNTIME_VERSION' in MAIN_PY,
)
# The path label table now exists once, in the chat panel (app.js); the saving page was folded
# into Usage and used to carry a second copy. Labels moved into the i18n dictionary: the table
# holds keys and window.t() resolves them when drawing. Both halves are checked: app.js points the
# bot path at the right key, and the key carries the right words.
vi_words = json.loads((ROOT / 'dashboard' / 'i18n' / 'vi.json').read_text(encoding='utf-8'))
en_words = json.loads((ROOT / 'dashboard' / 'i18n' / 'en.json').read_text(encoding='utf-8'))
app_js = (ROOT / 'dashboard' / 'app.js').read_text(encoding='utf-8')
# The key must say "bot" in Vietnamese words of its own (not the English label copied over).
bot_label = vi_words.get('app.ctx_bot', '')
check(
    'giao diện có nhãn tiếng Việt cho đường bot',
    "bot: 'app.ctx_bot'" in app_js
    and 'bot' in bot_label.lower()
    and bot_label != en_words.get('app.ctx_bot'),
)

# Measured, not claimed: a bot prompt must be clearly smaller than the extra-saving capsule. That
# is the evidence that bots do not need those two phases. What a channel adds (pictures, split
# messages, reactions) is left out on both sides.
import context_compiler  # noqa: E402

capsule = (
    context_compiler.CORE_CONTRACT
    + 'Runtime identity: provider=x; model=y. '
    + context_compiler.ContextCompiler._channel_contract('dashboard')
    + context_compiler.dong_ho()
    + context_compiler.ContextCompiler._output_contract_text('dashboard')
)
bot_prompt = prompt_with(rules_off=['send_images', 'split_messages', 'reactions'])
check(
    f'prompt bot ({len(bot_prompt)} ký tự) nhỏ hơn capsule Siêu tiết kiệm ({len(capsule)} ký tự)',
    len(bot_prompt) < len(capsule),
)

print()
if failures:
    print(f'ĐỎ {len(failures)} mục: ' + ', '.join(failures))
    sys.exit(1)
print('Tất cả xanh.')
