"""Regression: a Codex session (or any MCP client) calls Naota tools and sends NO header of its own.

What went wrong: the hub could only learn the brain from the `X-Naota-Vault` header, and the one
writer of that header was Naota itself, when it started an engine process
(`mcp_hub.codex_vault_override` puts it into the `-c` argv, the other engines get a config file per
turn). The shared profile `~/.codex/<name>.config.toml` leaves the header out on purpose, so EVERY
Codex session the user started by hand arrived with `vault_root = None`, and `naota_task` refused
with "chưa biết đang làm việc trên brain nào". Nothing told the user what was missing.

How it behaves since the fix:
  1. Valid header      -> use it and add NO note line (unchanged from before).
  2. No header         -> use the brain of the conversation updated MOST RECENTLY ("the open
                          brain"), and EVERY tool result of that turn names the brain it ran on.
  3. No session yet    -> when BRAINS_DIR holds exactly ONE brain, use it (it cannot be wrong).
  4. Nothing to go on  -> still an error, but one that NAMES the missing header and the fix.

Run with:
    python tests/run.py hub_brain_mac_dinh
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

workdir = Path(tempfile.mkdtemp(prefix='naota-hub-brain-'))
brains_dir = workdir / 'brains'
state_dir = workdir / 'state'
for folder in ('Brain Default', 'Brain Phu'):
    (brains_dir / folder / 'Naota').mkdir(parents=True, exist_ok=True)
state_dir.mkdir(parents=True, exist_ok=True)
os.environ.update(
    NAOTA_STATE_DIR=str(state_dir),
    NAOTA_SESSIONS_DB=str(workdir / 'conversations.db'),
    BRAINS_DIR=str(brains_dir),
)

import mcp_hub  # noqa: E402
import sessions  # noqa: E402
import tasks  # noqa: E402

DEFAULT_BRAIN = str((brains_dir / 'Brain Default').resolve())
OTHER_BRAIN = str((brains_dir / 'Brain Phu').resolve())
# Sessions are ordered by update time, so two of them created back to back need a short gap.
GAP_S = 0.02

failures = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def write_text(path, text):
    Path(path).write_text(text, encoding='utf-8')


# A genuine Kanban queue whose files stay in the work folder.
tasks._FEATURE = tasks.TasksFeature(
    tasks.TasksDeps(
        brain_root=lambda brain: brain or DEFAULT_BRAIN,
        atomic_write_text=write_text,
        execute_workflow=lambda *args, **kwargs: None,
        workflows_dir=lambda brain: Path(brain) / 'workflows',
        build_system_prompt=lambda brain: '',
        aux_model=lambda: None,
        safe_tools=[],
        state_dir=state_dir,
    )
)


def fake_request(vault, body):
    """Just the parts of a Starlette Request that `mcp_hub.handle_http` reads."""
    headers = {'authorization': f'Bearer {mcp_hub.hub_token()}', 'x-naota-mode': 'full'}
    if vault is not None:
        headers['x-naota-vault'] = vault

    async def read_body():
        return body

    return SimpleNamespace(headers=headers, json=read_body)


def run_tool_message(name, args):
    # In lazy mode (many connectors) plugin tools sit behind `naota_run_tool`; going through that
    # meta-tool follows the same path whichever mode is on.
    arguments = {'name': name, 'args': args}
    return {
        'jsonrpc': '2.0',
        'id': 1,
        'method': 'tools/call',
        'params': {'name': 'naota_run_tool', 'arguments': arguments},
    }


async def call_tool(vault, name, args):
    mcp_hub.invalidate_cache()
    mcp_hub.quen_brain_dang_mo()
    response = await mcp_hub.handle_http(fake_request(vault, run_tool_message(name, args)))
    payload = json.loads(response.body.decode('utf-8'))
    blocks = (payload.get('result') or {}).get('content') or []
    return blocks[0]['text'] if blocks else json.dumps(payload, ensure_ascii=False)


async def list_tasks(vault):
    return await call_tool(vault, 'naota_task', {'op': 'list'})


async def check_header_cases():
    # 1. Two brains in BRAINS_DIR and no chat yet: nothing is guessed.
    answer = await list_tasks(None)
    check(
        'several brains and no session -> still refused, never the wrong brain',
        answer.startswith('ERROR:'),
    )
    check('the error names the missing header', 'X-Naota-Vault' in answer)
    check('the error points at the cause (the client MCP config)', 'cấu hình MCP' in answer)

    # 2. A header is present: the call runs and carries NO brain note.
    answer = await list_tasks(DEFAULT_BRAIN)
    check('with a header -> passes the brain gate', not answer.startswith('ERROR: chưa biết'))
    check('with a header -> no extra note line', 'brain đang mở' not in answer)

    # 3. No header, but chats exist: the brain of the newest chat is used.
    chats = sessions.get_store()
    stale = chats.create_session(brain=OTHER_BRAIN)
    chats.append_message(stale, 'user', 'cuộc cũ')
    await asyncio.sleep(GAP_S)
    current = chats.create_session(brain=DEFAULT_BRAIN)
    chats.append_message(current, 'user', 'cuộc đang nói')
    # Pinning the OLD chat sets a trap: `list_sessions` lists pinned chats first, so code that just
    # took the first listed session would answer Brain Phu, not the brain the user is talking in.
    chats.set_pinned(stale, True)

    answer = await list_tasks(None)
    check('no header -> runs on the open brain', not answer.startswith('ERROR:'))
    check('it says which brain it runs on', 'Brain Default' in answer)
    check('a pinned item does not steal the open brain', 'Brain Phu' not in answer)

    # 4. op=add works as well (what the incident asked for).
    answer = await call_tool(None, 'naota_task', {'op': 'add', 'title': 'việc thử từ phiên Codex'})
    check(
        'op=add works without the user adding a header',
        'Mã việc:' in answer or 'Đã giao việc' in answer,
    )
    check('op=add names the brain too', 'Brain Default' in answer)

    # 5. A header naming a folder that does not exist falls back and says the header was unusable.
    answer = await list_tasks(str(workdir / 'khong-co-that'))
    check(
        'a header pointing at a non-existent path -> no silent death',
        not answer.startswith('ERROR: chưa biết'),
    )
    check(
        'it says a header was sent but could not be used',
        'không có thật' in answer or 'không dùng được' in answer,
    )


asyncio.run(check_header_cases())


# 5b. The sessions.brain column may hold an ALIAS instead of a path.
# For the default brain the dashboard sends the word "brain", and sessions made earlier, or made
# early through /sessions/{id}/model|project, still hold it. The hub has to read it as the rest of
# Naota does, and a RELATIVE value like "." must never turn into a "brain" relative to the cwd.
def newest_session_on(brain):
    time.sleep(GAP_S)
    chats = sessions.get_store()
    chats.append_message(chats.create_session(brain=brain), 'user', 'lượt mới nhất')
    mcp_hub.quen_brain_dang_mo()


def resolve(header=''):
    root, source, _ = mcp_hub.resolve_vault(header)
    return root, source


newest_session_on('brain')
root, source = resolve()
check(
    "the latest session says 'brain' -> read as Brain Default",
    root == DEFAULT_BRAIN and source == 'phien',
)
root, source = resolve(OTHER_BRAIN)
check(
    'a valid header still beats the brain inferred from sessions',
    root == OTHER_BRAIN and source == 'header',
)

newest_session_on('.')
root, source = resolve()
check("the latest session says '.' -> NOT the process cwd", root != str(Path.cwd().resolve()))
check("'.' with several brains -> fail closed, no guess", root is None and source == '')

newest_session_on('Brain Phu')
root, source = resolve()
check('an odd relative path with several brains -> fail closed', root is None)

newest_session_on(OTHER_BRAIN)
root, source = resolve()
check('a proper absolute path -> exactly that brain', root == OTHER_BRAIN and source == 'phien')


# 6. A BRAINS_DIR holding ONE brain is used directly, with no session at all.
async def check_single_brain():
    single_dir = workdir / 'brains-don'
    (single_dir / 'Brain Default').mkdir(parents=True, exist_ok=True)
    # The store has to be EMPTY. `SessionStore.__init__` fixes its default db_path at import time,
    # so patching `sessions.DB_PATH` changes nothing: build a store on an empty database instead.
    empty_store = sessions.SessionStore(workdir / 'trong.db')
    with (
        mock.patch.dict(os.environ, {'BRAINS_DIR': str(single_dir)}),
        mock.patch.object(sessions, '_store', empty_store),
    ):
        mcp_hub.quen_brain_dang_mo()
        root, source = resolve()
        check(
            'exactly one brain -> falls back to it',
            root and Path(root).resolve() == (single_dir / 'Brain Default').resolve(),
        )
        check("the source is recorded as 'duy-nhat'", source == 'duy-nhat')
    mcp_hub.quen_brain_dang_mo()


asyncio.run(check_single_brain())

print(('ĐỎ: ' + str(len(failures))) if failures else 'XANH: tất cả đều qua')
sys.exit(1 if failures else 0)
