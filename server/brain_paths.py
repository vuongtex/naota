"""Where a brain lives on disk, and the small file helpers built on that.

Almost every feature of Naota starts by asking "which folder is this brain?" and then reads or
writes a note in it. Those answers live here:

- the default brain and the folder of any named brain, kept in memory (kept.py) so the event
  loop does not wait on the disk for them;
- the one spelling of a brain stored with a chat, and every older spelling still found;
- the folder, permission level and repositories of one chat turn;
- notes with YAML frontmatter, the agents/workflows/skills folders, an assistant's memory,
  tags and the lock that guards every edit of an assistant file;
- the File Manager's path rules: how high it may browse and how a path is confined there;
- a few small readers other routes share (the dataview note parser, the app version).

main.py is never imported here (routes/__init__.py, rule 1). Whatever main.py owns is read
through `host`, which looks the name up in main.py when it is used, so a test that replaces
`main.<name>` reaches this code too. Each function is imported back into main.py under the name
it had there.
"""

import asyncio
import datetime
import json
import os
import re
import sys
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from threading import Lock
from typing import Any

import yaml
from fastapi.responses import JSONResponse

import agent_assets
import agent_avatar
import agent_tags
import coding_store
import config
import default_brain
import fastyaml
import kept
import lenh_he_thong
import lesson_format
import localefmt
import naota_core
import skill_router
import workflow_graph

_lookup: dict = {}


class _MainNames:
    """main.py globals read at the moment they are used, never copied at import time."""

    def __getattr__(self, name: str):
        return _lookup['main_global'](name)


host = _MainNames()


def wire(main_global: Callable[[str], Any]) -> None:
    """main.py hands over its name lookup once, right after importing this module."""
    _lookup['main_global'] = main_global


# ---- File names ---------------------------------------------------------------------------

def clean_file_name(name) -> str:
    """A bare name that is safe to write: no folder part, odd characters become "_"."""
    base = os.path.basename(name or '').strip()
    cleaned = re.sub(r'[^\w\-. ()À-ỹ]', '_', base, flags=re.UNICODE)
    # Windows drops dots and spaces at the end by itself, and names such as CON or AUX are devices there. A
    # brain moves between machines, so this holds on every system.
    cleaned = cleaned.rstrip('. ')
    return _WINDOWS_DEVICE.sub(r'\1_\2', cleaned) or 'file'


_WINDOWS_DEVICE = re.compile(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$', re.IGNORECASE)


def free_path(folder, name) -> str:
    """`name` inside `folder` unless taken, else name_1, name_2 and so on before the suffix."""
    head, suffix = os.path.splitext(name)
    attempt, taken = os.path.join(folder, name), 0
    while os.path.exists(attempt):
        taken += 1
        attempt = os.path.join(folder, f'{head}_{taken}{suffix}')
    return attempt


IMG_EXTS = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp')
# Uploads wait in staging under STATE_DIR: /data/state on Docker or a VPS, server/ locally. It is
# the one folder writable everywhere; the code tree is read-only for the container user, so a
# staging folder there made every upload fail with HTTP 500 (config.py follows the same rule).
STAGING = config.STATE_DIR / '.staging'


# ---- The default brain and the folder of a brain -------------------------------------------

def default_brain_folder() -> Path:
    """The default brain's folder (`Brain Default` under BRAINS_DIR until the owner picks
    another one through POST /brains/default, see default_brain.py).

    Nearly every request asks for it, so the answer comes from memory (kept.py) instead of a
    stat and a mkdir on the event loop; `_brain_paths_changed()` makes it read the disk again."""
    return _DEFAULT_BRAIN_DIR.get()


def _find_default_brain() -> Path:
    chosen = default_brain.path(host.BRAINS_DIR)
    with suppress(Exception):
        chosen.mkdir(parents=True, exist_ok=True)
    return chosen


_DEFAULT_BRAIN_DIR = kept.Value(
    lambda: _find_default_brain(), key=lambda: str(host.BRAINS_DIR), name='default brain')
# Whether a named brain is a folder, remembered per path for the same reason.
_BRAIN_IS_DIR = kept.Keyed(lambda folder: os.path.isdir(folder), name='brain folder')


def _brain_paths_changed():
    """A brain was just created, removed or made the default inside Naota: forget what was
    remembered. Changes from outside (a restore, an import, by hand) show up after
    kept.RECHECK_S on their own."""
    for remembered in (_DEFAULT_BRAIN_DIR, _BRAIN_IS_DIR):
        remembered.drop()
    kept.forget_resolved()


def brain_folder(brain) -> str:
    """Folder of `brain`; "", "brain" or a path that is not a folder mean the default brain."""
    if brain and brain != "brain" and _BRAIN_IS_DIR.get(brain):
        return brain
    return str(default_brain_folder())


def canonical_brain_key(brain) -> str:
    """The single spelling of a brain saved with a session: its resolved absolute path.

    Channels name one brain differently (the dashboard sends "brain" from currentBrainPath,
    Telegram and loops send a path), so new sessions all store this form; older rows are found
    through `brain_key_spellings`."""
    root = host._brain_root(str(brain or ''))
    with suppress(OSError):
        return kept.resolved(root)
    return f'{root}'


def brain_key_spellings(brain) -> list:
    """All spellings that mean this brain when filtering sessions; [] means do not filter.

    Next to the canonical path it keeps what the caller passed, the unresolved folder and, for
    the default brain, the bare word "brain", so chats saved before the canonical key existed
    still match without a migration."""
    asked = str(brain or '').strip()
    if not asked:
        return []
    folder = str(host._brain_root(asked))
    resolved = folder
    with suppress(OSError):
        resolved = str(Path(folder).resolve())
    found = [asked]
    found += [s for s in dict.fromkeys((folder, resolved)) if s and s not in found]
    default_one = False
    with suppress(OSError):
        default_one = resolved == str(default_brain_folder().resolve())
    if default_one and 'brain' not in found:
        found.append('brain')
    return found


def same_brain(first: str, second: str) -> bool:
    """Two stored keys for one brain ("brain", a relative or an absolute path)?"""
    if first == second:
        return True
    with suppress(Exception):
        return host._brain_key(first) == host._brain_key(second)
    return first == second


def picker_value(stored_key) -> str:
    """The dashboard picker value of a stored key: "brain" for the default, else path:<dir>."""
    default_one = False
    with suppress(Exception):
        default_one = same_brain(str(stored_key or ''), str(default_brain_folder()))
    return 'brain' if default_one or not stored_key else f'path:{stored_key}'


def brain_subfolder(root, name: str, legacy_rel: str) -> Path:
    """<root>/<name> in today's flat layout. A brain not migrated yet keeps its old place
    (<root>/<legacy_rel>, such as Naota/agents); with neither present the new one is created."""
    flat, legacy = Path(root) / name, Path(root) / legacy_rel
    if not flat.is_dir() and legacy.is_dir():
        return legacy
    if not flat.is_dir():
        flat.mkdir(parents=True, exist_ok=True)
    return flat


def find_or_make_subfolder(parent: str, pattern: str, fallback: str) -> str:
    """The child folder of `parent` whose name matches `pattern` (Sources, Attachments...),
    created under the name `fallback` when there is none."""
    base = parent if os.path.isdir(parent) else str(default_brain_folder())
    with suppress(Exception):
        for child in os.listdir(base):
            full = os.path.join(base, child)
            if os.path.isdir(full) and re.match(pattern, child.strip(), re.IGNORECASE):
                return full
    created = os.path.join(base, fallback)
    os.makedirs(created, exist_ok=True)
    return created


def managed_brain_folder(brain: str):
    """Folder of a brain Naota manages ("brain", "path:<folder>", an absolute path or a name in
    BRAINS_DIR), or None. Only folders inside BRAINS_DIR count: elsewhere could be anything."""
    asked = (brain or '').strip()
    if asked in ('', 'brain'):
        candidate = default_brain_folder()
    elif asked.startswith('path:'):
        candidate = Path(asked[len('path:'):])
    elif os.path.isabs(asked):
        candidate = Path(asked)
    else:
        candidate = Path(host.BRAINS_DIR) / host._safe_brain_name(asked)
    with suppress(OSError):
        folder, parent = candidate.resolve(), Path(host.BRAINS_DIR).resolve()
        if folder != parent and parent in folder.parents and folder.is_dir():
            return folder
    return None


def brain_refusal(vi: str, en: str, status: int):
    return JSONResponse({'ok': False, 'error': localefmt.chu(vi, en)}, status_code=status)


async def stream_upload_to_disk(upload, dest: str, chunk: int = 1024 * 1024) -> None:
    """Copy an upload to disk 1 MB at a time, yielding to the event loop in between. Holding a
    big file in RAM stalled the worker until the proxy (Caddy, Hostinger) reset the request."""
    with open(dest, 'wb') as out:
        while block := await upload.read(chunk):
            out.write(block)


# ---- One chat turn: its folder, its permission level, its repositories --------------------

def inherited_repo_names(row, persona, brain: str) -> list:
    """GitHub repos a chat inherits: its project's, then its assistant's for a private chat on
    the Partners page (2026-11-15). github_repos.seed_session decides which are still missing."""
    def project_repos(project):
        return host.get_store().project_repo_names(project)

    def agent_repos(slug):
        frontmatter = host._read_md(host._agents_dir(brain) / f'{slug}.md')[0]
        return agent_assets.repo_names(frontmatter)

    asks = []
    project = (row or {}).get('project_id') or ''
    if project:
        asks.append(('project', project, project_repos))
    if persona and persona[0] == 'agent':
        asks.append(('agent', persona[1], agent_repos))
    collected = []
    for kind, key, read in asks:
        try:
            collected.extend(read(key))
        except Exception as err:  # noqa: BLE001 - this turn simply inherits nothing from it
            print(f'[repo seed] {kind} {key}: {type(err).__name__}: {err}', file=sys.stderr)
    return collected


async def attach_inherited_repos(ws, row, brain: str, persona) -> None:
    """Attach the project's or assistant's repos before the engine starts, so this very turn
    already runs in them. Each repo is offered once (a detached one stays detached); a failure
    costs one chat line, never the turn, and the next turn tries again."""
    sid = (row or {}).get('id') or ''
    if not sid:
        return

    async def tell(kind, vi, en):
        await ws.send_text(json.dumps({'type': kind, 'content': localefmt.chu(vi, en)}))

    try:
        github_repos = __import__('github_repos')
        wanted = await asyncio.to_thread(host._inherited_repos, row, persona, brain)
        seeded = set()
        if wanted:
            seeded = set(await asyncio.to_thread(github_repos.seeded, sid))
        if not [name for name in wanted if name.lower() not in seeded]:
            return
        await tell('status', 'Đang gắn repository GitHub vào cuộc này...',
                   'Attaching the GitHub repositories to this chat...')
        result = await asyncio.to_thread(
            github_repos.seed_session, sid, brain, str(host._brain_root(brain)), wanted)
    except Exception as err:  # noqa: BLE001 - an inherited repo never breaks the turn
        print(f'[repo seed] {sid[:12]}: {type(err).__name__}: {err}', file=sys.stderr)
        return
    if result.get('attached'):
        print(f"[repo seed] {sid[:12]} attached {', '.join(result['attached'])}", file=sys.stderr)
    for miss in result.get('failed') or []:
        name, why = miss['full_name'], miss['error']
        await tell(
            'system',
            f'Chưa gắn được repository {name} vào cuộc này: {why}. Lượt sau Naota thử lại.',
            f'Could not attach {name} to this chat: {why}. Naota tries again next turn.',
        )


def coding_prompt_block(row, brain: str = '') -> str:
    """Prompt block of a chat tied to code: folder, branch, what its permission level means.

    A Coding page chat gets the whole block (a cwd alone leaves the model guessing paths, and in
    Plan mode it has to be told to plan and stop); a chat with a folder pinned from the composer
    gets the short pinned-folder block; anything else gets "", harmless to append."""
    with suppress(Exception):
        chat = row or {}
        sid = chat.get('id') or ''
        if not sid:
            return ''
        if str(chat.get('channel') or '').startswith('coding:'):
            text = coding_store.khoi_prompt(sid)
        else:
            text = coding_store.pinned_folder_prompt(sid, host._brain_root(brain) if brain else '')
        try:
            text += __import__('github_repos').prompt_block(sid, brain)
        except Exception as err:  # noqa: BLE001 - GitHub trouble never breaks the turn
            print(f'[github prompt] {type(err).__name__}: {err}', file=sys.stderr)
        return text
    return ''


def turn_permission(row, user_message='') -> str:
    """Permission level of one turn. A Coding page chat follows the chip on its page; any other
    chat stays at `full`, the old default of `_apply_mcp`. A message opening with a `/plan`
    block runs at `suggest`, the strictest level, so `/plan` can only ever tighten a turn."""
    planning = lenh_he_thong.la_luot_ke_hoach(user_message)
    if planning:
        return 'suggest'
    level = 'full'
    with suppress(Exception):
        chat = row or {}
        sid = chat.get('id') or ''
        if sid and str(chat.get('channel') or '').startswith('coding:'):
            level = coding_store.muc_quyen_cua_phien(sid)
    return level


# ---- Notes with frontmatter ---------------------------------------------------------------

def slug_keeping_accents(text: str) -> str:
    """Lowercase slug that keeps accented letters: punctuation out, spaces and "_" become "-"."""
    words = re.sub(r'[^\w\s-]', '', (text or '').strip().lower(), flags=re.UNICODE)
    return re.sub(r'[\s_]+', '-', words)[:60] or 'item'


def ascii_slug(text: str) -> str:
    """Slug without diacritics (a-z0-9-); skill folders use it because Claude Code loads plain
    ASCII folder names more reliably."""
    from unicodedata import category, normalize

    spelled = (text or '').replace('đ', 'd').replace('Đ', 'D')
    return slug_keeping_accents(''.join(c for c in normalize('NFD', spelled) if category(c) != 'Mn'))


def read_note(path):
    """(frontmatter, body) of a note: ({}, "") when unreadable, ({}, text) without frontmatter,
    and an empty dict when the frontmatter is not a mapping."""
    text = None
    with suppress(Exception):
        text = Path(path).read_text(encoding='utf-8')
    if text is None:
        return {}, ''
    halves = fastyaml.split_frontmatter(text)
    if not halves:
        return {}, text
    loaded = {}
    with suppress(Exception):
        loaded = fastyaml.safe_load(halves[0]) or {}
    return (loaded if isinstance(loaded, dict) else {}), halves[1].strip()


def write_note(path, meta, body) -> None:
    """Write a note with YAML frontmatter in one atomic step."""
    dumped = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip()
    host._atomic_write_text(path, '---\n' + dumped + '\n---\n\n' + f'{body}\n')


def header_unreadable(path) -> bool:
    """True for a file that has frontmatter `read_note` could not read (YAML broken by hand). It gives {} for
    such a file, and writing that back would drop every key."""
    if read_note(path)[0]:
        return False
    text = ''
    with suppress(OSError, UnicodeDecodeError):
        text = Path(path).read_text(encoding='utf-8')
    halves = fastyaml.split_frontmatter(text)
    return bool(halves and halves[0].strip())


def header_refusal():
    """The answer when a save would lose an unreadable header."""
    return JSONResponse(
        {
            'ok': False,
            'code': 'frontmatter_unreadable',
            'error': localefmt.chu(
                'Phần đầu file (frontmatter) đang hỏng, chưa ghi gì. Sửa file trước rồi thử lại.',
                'The file header (frontmatter) is broken; nothing was saved. Fix the file and try again.',
            ),
        },
        status_code=422,
    )


def today_iso() -> str:
    return datetime.date.today().isoformat()


# One `group` key, with one default name, sorts skills, agents and workflows alike: the Studio
# page, the Naota/index.md index and what the AI creates all classify capabilities the same way.
DEFAULT_GROUP = 'Chung'


def group_of(meta) -> str:
    """Group a capability declares in its frontmatter; "Chung" when it declares none."""
    value = (meta or {}).get('group')
    return DEFAULT_GROUP if value is None else (str(value).strip() or DEFAULT_GROUP)


def agent_tag_view(meta) -> dict:
    """Agents carry several `tags` (workflows and skills keep `group`). `group` is still sent as
    the first tag, or "Chung", for pages an old browser cache still draws.

    `tag_keys` follows `tags` one by one with the identity the host compares on
    (agent_tags.tag_key, a Unicode casefold), so the page counts and filters the way the server
    does: "Straße" and "STRASSE" are one tag."""
    own = agent_tags.tags_of(meta)
    keys = [agent_tags.tag_key(each) for each in own]
    return {'tags': own, 'tag_keys': keys, 'group': own[0] if own else DEFAULT_GROUP}


# Every read-modify-write or delete of an assistant file (tags, the form, documents and links,
# deleting it) holds this lock, and only on a worker thread, never on the event loop. Without
# it a worker that had read the file could write it back after a delete answered 200.
_AGENT_META_LOCK = Lock()


class AgentGoneError(Exception):
    """The file vanished before the write got the lock; writing anyway would bring a deleted
    assistant back, so nothing is written."""


def edit_note_meta(path, change, only_if=None) -> dict:
    """Apply `change(meta)` to a note's frontmatter and write it back atomically; the body and
    every other key stay put. Nothing is written when `only_if()` returns False. Assistant files
    go through `edit_agent_meta`, which holds the lock; this takes none. A deleted file raises
    `AgentGoneError` instead of being recreated."""
    note = Path(path)
    # Looked at only now, under the caller's lock: earlier would let a delete slip in.
    if not note.is_file():
        raise AgentGoneError(f'{path}')
    meta, body = host._read_md(path)
    if not meta:
        # Present but unreadable frontmatter (hand-edited YAML) would lose every key if
        # written back now, so the owner repairs the file first.
        halves = fastyaml.split_frontmatter(note.read_text(encoding='utf-8'))
        if halves and halves[0].strip():
            raise ValueError('frontmatter_unreadable')
    updated = dict(meta or {})
    change(updated)
    if only_if is None or only_if():
        host._write_md(path, updated, body)
    return updated


def edit_agent_meta(path, change, only_if=None) -> dict:
    """`edit_note_meta` under `_AGENT_META_LOCK`: two tag edits cannot overwrite each other and
    a delete cannot land between read and write. Worker threads only."""
    with _AGENT_META_LOCK:
        return host._sua_meta_file(path, change, only_if)


TAG_ERROR_TEXT = {
    'tag_too_long': ('Tag dài quá 40 ký tự.', 'A tag can be at most 40 characters.'),
    'too_many_tags': ('Một agent gắn tối đa 20 tag.', 'An agent can carry at most 20 tags.'),
    'bad_tags': ('Danh sách tag không hợp lệ.', 'The tag list is not valid.'),
    'stale_client': (
        'Trang đã cũ so với dữ liệu (agent này có nhiều tag). Tải lại trang (F5) rồi thử lại.',
        'This page is out of date (the agent has several tags). Reload the page (F5) and try again.',
    ),
    'group_and_tags': (
        'Không gửi cùng lúc nhóm và tag cho agent.',
        'Do not send a group and tags together for an agent.',
    ),
    'tags_not_for_kind': ('Chỉ agent mới có tag.', 'Only agents have tags.'),
}
TAG_ERROR_FALLBACK = ('Không lưu được tag.', 'The tags could not be saved.')


def tag_refusal(code: str, status: int = 400):
    """JSON refusal of a tag edit, in words the owner understands."""
    vi, en = TAG_ERROR_TEXT.get(code, TAG_ERROR_FALLBACK)
    return JSONResponse({'ok': False, 'code': code, 'error': localefmt.chu(vi, en)}, status_code=status)


# ---- Agents, workflows, skills ------------------------------------------------------------

def agents_folder(brain) -> Path:
    return brain_subfolder(host._brain_root(brain), 'agents', 'Naota/agents')


def workflows_folder(brain) -> Path:
    return brain_subfolder(host._brain_root(brain), 'workflows', 'Naota/workflows')


def skills_folder(brain) -> Path:
    """<brain>/skills, flat like agents and workflows; system_sync.mirror_skills keeps the
    .claude/skills copy that native Claude Code reads."""
    return skill_router.skills_base(host._brain_root(brain), canonical=True)


def agent_memory_text(brain, slug) -> str:
    """memory/agents/<slug>/MEMORY.md of one assistant; "" when missing or unreadable."""
    target = host._brain_memory_dir(brain) / 'agents' / slug / 'MEMORY.md'
    with suppress(Exception):
        return target.read_text(encoding='utf-8') if target.exists() else ''
    return ''


def agent_file_path(brain: str, slug: str):
    """The assistant's file, or None. The slug comes from the URL and becomes a file name, so
    checking it is what keeps `../../x` out of the agents folder."""
    valid = skill_router.valid_file_slug(slug)
    return host._agent_file(brain, slug) if valid else None


def recalled_memory_block(brain, slug, query) -> str:
    """[RECALLED MEMORY] for one message to assistant `slug`, with a blank line after it; ""
    when nothing matches, the memory is small (see agent_recall.min_chars) or anything fails."""
    ready = host._agent_recall_prepare(brain, slug)
    if ready is None or not ready.indexed:
        return ''
    try:
        block, hits = host._agent_recall_engine().recall(ready, query)
    except Exception as err:  # noqa: BLE001
        print(f'[agent recall] {slug}: {type(err).__name__}: {err}', file=sys.stderr)
        return ''
    # Receipt of the turn: what came back against what loading it all would have cost.
    receipt = (f'[agent recall] {slug}: {len(hits)} passages, {len(block):,} chars recalled, '
               f'{len(ready.memory_text):,} in the prompt, memory {ready.plan.total_chars:,}')
    print(receipt, file=sys.stderr)
    host._agent_recall_enrich_soon()
    return block + '\n\n' if block else ''


def split_lessons(output):
    """(lessons, cleaned output) of one agent answer.

    Every NAOTA_LESSON line leaves the text, because the text goes on into the next step's
    {{prev}} and onto the screen. Only lessons stating situation, action and evidence come back
    (lesson_format): a lesson with nothing observed behind it is a guess, and a
    stored guess misleads every later run."""
    if not output or 'NAOTA_LESSON' not in output:
        return [], output
    marker = host._BAI_HOC_RE
    offered = [hit.group(1).strip() for hit in marker.finditer(output)][:3]
    rest = re.sub(r'\n{3,}', '\n\n', marker.sub('', output)).strip()
    return lesson_format.accept(each for each in offered if each), rest


def rules_as_lessons(rules, where):
    """NAOTA_RULE lines from a turn the owner did not speak in, kept only as qualified lessons.

    A workflow step, a team turn not answering the owner, a private chat turn without an owner
    message: nothing there proves the owner gave the rule, since the agent may have read a
    customer, a web page or another agent. Such a line survives only the evidence check that
    NAOTA_LESSON lines pass; a one-sentence rule has neither situation nor evidence. Rules from
    the owner's own message take another path (`_ket_luot_agent`)."""
    offered = [rule for rule in rules or [] if rule]
    passed = lesson_format.accept(iter(offered))
    if len(offered) > len(passed):
        print(f'[agent-memory] {where}: dropped {len(offered) - len(passed)} NAOTA_RULE line(s) '
              'from a turn without the owner (no situation and evidence)', file=sys.stderr)
    return passed


def append_agent_run(brain, slug, task, out) -> None:
    """One entry in memory/agents/<slug>/runs/<date>.md; a failure is ignored."""
    asked = host._agent_run_task_text(task)
    with suppress(Exception):
        folder = host._brain_memory_dir(brain) / 'agents' / slug / 'runs'
        folder.mkdir(parents=True, exist_ok=True)
        when = localefmt.now()
        # The task is cut too: a retried step carrying the previous output can be many KB.
        entry = '\n'.join(('', f"## {when.strftime('%H:%M')}", f'**Task:** {asked[:2000]}', '',
                           f'**Kết quả:** {out[:1500]}', ''))
        with open(folder / f"{when.strftime('%Y-%m-%d')}.md", 'a', encoding='utf-8') as log:
            log.write(entry)


# Plain functions behind thin route handlers. Telegram calls these: a handler called directly
# keeps fastapi Query objects for missing arguments, which break deep in path handling.

def agents_index(brain, *, kem_prompt=True) -> list:
    """All assistants of a brain, for GET /agents and Telegram.

    `kem_prompt=False` drops each system prompt: prompts are nearly the whole payload (hundreds
    of KB with a dozen assistants) while the Partners list shows only name, role, group and
    face; the editor fetches the one it needs from GET /agents/get."""
    listing = []
    for path in sorted(host._agents_dir(brain).glob('*.md')):
        if naota_core.is_core_slug(path.stem):
            continue  # GET /agents puts the system assistant first by itself
        meta, body = host._read_md(path)
        item = dict(
            slug=path.stem,
            name=meta.get('name', path.stem),
            role=meta.get('role', ''),
            skills=meta.get('skills', []) or [],
            model=meta.get('model', ''),
        )
        item.update(agent_tag_view(meta))
        item.update({
            "model_provider": meta.get("model_provider", ""),
            'chatgpt_voice': meta.get('chatgpt_voice', ''),
            'pinned': bool(meta.get('pinned')),
            'avatar': agent_avatar.for_agent(meta, path.stem),
        })
        if kem_prompt:
            item['prompt'] = body
        listing.append(item)
    # Last chat per assistant channel; an older session store without the helper gives zeros.
    seen = {}
    with suppress(Exception):
        seen = host.get_store().moc_cap_nhat_theo_kenh(host._brain_keys(brain), 'agent:')
    for item in listing:
        item['last_chat_at'] = float(seen.get('agent:' + item['slug'], 0) or 0)
    return listing


def form_flag(value) -> bool:
    return str(value).strip() in ('1', 'true', 'True', 'on')


def mtime_or_none(path):
    with suppress(OSError):
        return Path(path).stat().st_mtime
    return None


def use_count(record) -> int:
    # A hand-edited value that is not a number counts as zero instead of breaking the page.
    with suppress(TypeError, ValueError):
        return int(record.get('use_count', 0) or 0)
    return 0


def load_workflow_graph(brain, slug):
    """The workflow compiled and validated as a graph; None when missing or invalid."""
    source = host._workflows_dir(brain) / f'{slug}.md'
    with suppress(Exception):
        if source.exists():
            return workflow_graph.compile_workflow(host._read_md(source)[0], slug)
    return None


def app_version() -> str:
    with suppress(Exception):
        return (host.PROJECT_ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    return ''


# ---- File Manager paths -------------------------------------------------------------------
# How high the File Manager may climb: on localhost the drive holding the brain (so data beside
# the vault can be reached), on a public bind (VPS, login) the brain itself, unless
# NAOTA_FILES_ROOT says otherwise. Browsing starts at the brain and no ../ gets above the top.

TEXT_SUFFIXES = {
    '.md', '.txt', '.json', '.yaml', '.yml', '.csv', '.js', '.ts', '.py', '.html', '.css',
    '.toml', '.ini', '.log', '.sh', '.bat', '.xml', '.svg', '.env',
}


def browse_ceiling(brain: str) -> Path:
    """Top folder of the File Manager; it always contains the brain.

    NAOTA_FILES_ROOT: `brain` or `vault` = the brain only, `drive` or `root` = the brain's
    drive, an absolute path = that folder if it holds the brain. Unset: the drive on localhost,
    the brain only on a public bind, so a whole drive is never served over the web."""
    home = Path(host._brain_root(brain)).resolve()
    drive = Path(home.anchor or home)
    wish = os.getenv('NAOTA_FILES_ROOT', '').strip()
    word = wish.lower()
    top = None
    if not wish:
        top = None if config.require_login() else drive
    elif word in ('brain', 'vault'):
        top = home
    elif word in ('drive', 'root'):
        top = drive
    elif Path(wish).expanduser().is_dir():
        top = Path(wish).expanduser().resolve()
    if top is None or not (home == top or top in home.parents):
        return home  # public bind, an unusable setting, or a top that misses the brain
    return top


_STORED_PATH = re.compile(r'^\s*(?:-\s+)?path:\s*(.+?)\s*$', re.M)


def _agent_file_paths(brain: str) -> set:
    """Stored paths of the documents attached to the assistants of this brain (`assets.files`)."""
    stored = set()
    for note in sorted(host._agents_dir(brain).glob('*.md')):
        with suppress(OSError):
            text = note.read_text(encoding='utf-8', errors='replace')
            if 'assets' not in text:
                continue
            files = agent_assets.doc(host._read_md(note)[0] or {})['files']
            # A header that cannot be read must not cost its documents: take every `path:` line.
            found = {str(row['path']) for row in files} or {
                hit.strip('\'"') for hit in _STORED_PATH.findall(text)
            }
            stored |= {path for path in found if path}
    return stored


def attached_file_paths(brain: str) -> set:
    """Absolute paths of every file attached to a project, chat or assistant of this brain.

    The media sweeper never deletes them and the Browser page's Downloads panel marks them as
    used. Stored paths are relative, so each is joined to both the browse top and the brain: a
    spare path that does not exist costs nothing, a missing one could cost a real file."""
    stored = set()
    with suppress(Exception):  # no store yet: nothing is attached
        store = host.get_store()
        stored = store.all_project_file_paths() | store.all_session_file_paths()
    with suppress(Exception):
        stored |= _agent_file_paths(brain)
    if not stored:
        return set()
    bases = (str(host._files_root(brain)), host._brain_root(brain))
    return {os.path.join(base, rel.replace('\\', '/')) for rel in stored for base in bases}


def tidy_rel(rel: str) -> str:
    return (rel or '').strip().replace('\\', '/').lstrip('/')


def inside_folder(folder: Path, target: Path) -> bool:
    return target == folder or folder in target.parents


def outside_area_error() -> ValueError:
    return ValueError(localefmt.chu('Đường dẫn ngoài phạm vi cho phép',
                                    'The path is outside the allowed area'))


def confined_path(brain: str, rel: str) -> Path:
    """`rel` under the browse top; ValueError when it climbs out with ../."""
    top = host._files_root(brain)
    found = (top / tidy_rel(rel)).resolve()
    if inside_folder(top, found):
        return found
    raise outside_area_error()


def is_key_store(path: Path) -> bool:
    """The file of the private key box (private_keys.py), or a copy set aside next to it: never read,
    shared or zipped through the file routes, whatever the browse top is."""
    return path.name.lower().startswith('private_keys.json')


def readable_path(brain: str, rel: str) -> Path:
    """`rel` for reading or serving, first against the browse top (paths from /files/list),
    then against the brain (links and images the AI writes in chat).

    With the top above the brain (the whole drive on localhost) a vault path such as
    'videos/x.mp4' would otherwise land on the drive and 404. Both stay inside the top. Only
    for reads: writes, deletes and renames use `confined_path`, so a new file means one thing."""
    top = host._files_root(brain)
    rel = tidy_rel(rel)
    on_top = (top / rel).resolve()
    allowed = inside_folder(top, on_top) and not is_key_store(on_top)
    if allowed and on_top.exists():
        return on_top
    home = Path(host._brain_root(brain)).resolve()
    if home != top:
        in_brain = (home / rel).resolve()
        if inside_folder(home, in_brain) and in_brain.exists() and not is_key_store(in_brain):
            return in_brain
    if allowed:
        return on_top  # missing in both places: answer against the top, so the 404 is consistent
    raise outside_area_error()


def ceiling_rel(root: Path, target: Path) -> str:
    """POSIX path of `target` under the top `root`; "" for the top itself."""
    return '' if target == root else str(target.relative_to(root)).replace('\\', '/')


# ---- The note parser behind the dataview index --------------------------------------------

_FENCE_RE = re.compile(r'\s*(`{3,}(?=[^`]*$)|~{3,})')


def scan_note(text):
    """(frontmatter, tags, tasks) of one .md file. Lines inside ``` or ~~~ fences are skipped so code
    examples give no tasks or tags; task line numbers count from 1 over the whole file, so
    /files/taskcheck flips the right line. Task and tag syntax live in routes/notes_share.py."""
    meta, body = {}, text
    halves = fastyaml.split_frontmatter(text)
    if halves:
        loaded = None
        with suppress(Exception):
            loaded = fastyaml.safe_load(halves[0])
        if isinstance(loaded, dict):
            meta = host._json_safe_fm(loaded)
        body = halves[1]
    skipped = 0 if body is text else text[:len(text) - len(body)].count('\n')
    tag_re, task_re = host._MD_TAG_RE, host._MD_TASK_RE
    tags = host._frontmatter_tags(meta)
    tasks, fence = [], ''  # `fence`: the marks that opened the code block we are in
    for number, line in enumerate(body.split('\n'), start=skipped + 1):
        mark = _FENCE_RE.match(line)
        if fence:
            # Only the same mark, at least as long and alone on its line, closes the block.
            if mark and mark.group(1).startswith(fence) and not line[mark.end():].strip():
                fence = ''
            continue
        if mark:
            fence = mark.group(1)
            continue
        tags.update('#' + hit.group(1) for hit in tag_re.finditer(line))
        task = task_re.match(line)
        if task is None:
            continue
        said = task.group(4).rstrip('\r').strip()
        shown, extra = host._md_task_fields(said)
        item = dict(line=number, raw=line.rstrip('\r'), text=shown,
                    checked=task.group(3).lower() == 'x',
                    tags=['#' + hit.group(1) for hit in tag_re.finditer(said)])
        item.update(extra)
        tasks.append(item)
    return meta, sorted(tags), tasks
