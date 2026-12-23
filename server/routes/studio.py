"""Studio routes: the Partners page (assistants), the Naota Core card, the documents and links
attached to one assistant, and the skill catalogue.

The module also carries what those pages lean on: memory recall for an assistant (a big memory
reaches its prompt through search, not whole) and the writers of an assistant's self-learned
lessons and owner rules.

Several helpers stay in main.py because the rest of main calls them everywhere: the note readers
(`_read_md`, `_write_md`), the folder helpers (`_agents_dir`, `_skills_dir`, `_agent_md_path`),
the shared recall engine and the plain indexes (`agents_index`, `skills_index`). They reach this
module through `StudioDeps`, which main fills with lambdas, so every call looks the name up in
main again. That is deliberate: a test that swaps `main.<name>` still changes what runs here."""

import asyncio
import contextlib
import os
import re
import shutil
import sys
import threading
import unicodedata
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Form, Query
from fastapi.responses import JSONResponse

import agent_assets
import agent_avatar
import agent_pulse
import agent_recall
import agent_rules
import agent_tags
import aux_engine
import brain_paths
import chat_recall
import config as cfgmod
import engine
import lesson_format
import localefmt
import memory_control
import naota_core
import resonance_store
import share_render
import skill_router
import system_sync
import voice_live
import workflow_chat_glue


class StudioDeps(NamedTuple):
    """What the studio needs from main.py. Each field is a callable, read when it is used."""

    brain_root: Callable[[str], Path]
    brain_key: Callable[[str], str]
    brain_keys: Callable[[str], list]
    brain_memory_dir: Callable[[str], Path]
    default_brain_dir: Callable[[], Path]
    read_md: Callable[[Any], tuple]
    write_md: Callable[[Any, dict, str], None]
    atomic_write_text: Callable[[Any, str], None]
    today: Callable[[], str]
    ascii_slug: Callable[[str], str]
    agents_dir: Callable[[str], Path]
    skills_dir: Callable[[str], Path]
    agent_md_path: Callable[[str, str], Any]
    agent_memory: Callable[[str, str], str]
    agent_tag_fields: Callable[[dict], dict]
    agent_reasoning: Callable[[dict], str]
    stored_provider: Callable[[str], str]
    meta_lock: Callable[[], Any]
    tag_refusal: Callable[[str, int], JSONResponse]
    form_flag_on: Callable[[Any], bool]
    same_brain: Callable[[str, str], bool]
    agents_index: Callable[[str, bool], list]
    skills_index: Callable[[str], list]
    recall_engine: Callable[[], Any]
    recall_block: Callable[[str, str, str], str]
    readable_suffixes: Callable[[], set]
    safe_serve_path: Callable[[str, str], Path]
    text_call: Callable[..., str]
    get_store: Callable[[], Any]
    resonance_store: Callable[[], Any]
    resonance_store_loaded: Callable[[], bool]
    team_api: Callable[[], Any]
    core_pin: Callable[[dict], dict]
    core_reasoning: Callable[[dict], str]
    core_model_view: Callable[[dict], dict]
    set_core_pin: Callable[[str, str], Any]
    provider_def: Callable[[str], Any]
    auto_agent_model: Callable[[dict, str], dict]
    clear_agent_chat_pins: Callable[[str, str], None]
    asset_target: Callable[[str, str], Any]
    asset_missing: Callable[[], JSONResponse]
    project_text_refused: Callable[[str], Any]
    suspend_skill: Callable[[str, str], None]


router = APIRouter()
_wiring: dict = {'deps': None}


def _main() -> StudioDeps:
    return _wiring['deps']


# Thin forwarders for the helpers used on almost every route, so the handlers read like plain
# code rather than a chain of `_main().` lookups.
def _read_md(path):
    return _main().read_md(path)


def _write_md(path, meta, body):
    _main().write_md(path, meta, body)


def _brain_root(brain):
    return _main().brain_root(brain)


def _meta_lock():
    return _main().meta_lock()


async def _set_core_pin(provider: str, model: str):
    return await _main().set_core_pin(provider, model)


def _model_settings() -> dict:
    return cfgmod.read_settings().get('model', {})


# ---- Agent recall: what part of an assistant's memory reaches one message ----

RECALL_NOTE = (
    '\nYour long-term memory and attached documents are searchable. Only the text above is '
    'always loaded; the notes that match a message arrive at the top of that message under '
    '[RECALLED MEMORY]. To look up anything else, call `naota_recall` (op=search, '
    'agent=`{slug}`, query=...). Search before you say you do not know or do not remember '
    'something about this role.\n'
)


def recall_scope(brain, slug) -> str:
    return f'{_main().brain_key(brain)}::{slug}'


def _folder_documents(folder: Path, prefix: str) -> list:
    """Readable documents inside an attached folder as (source id, path), hidden paths left out,
    no more than agent_recall.FOLDER_FILES_MAX of them."""
    suffixes = _main().readable_suffixes()
    picked = []
    for item in sorted(folder.rglob('*')):
        if len(picked) >= agent_recall.FOLDER_FILES_MAX:
            break
        if not item.is_file() or item.suffix.lower() not in suffixes:
            continue
        relative = item.relative_to(folder)
        if not any(part.startswith('.') for part in relative.parts):
            picked.append((prefix + relative.as_posix(), item))
    return picked


def recall_documents(brain, meta) -> list:
    """(source id, path) for each text document attached to an assistant, the files of an
    attached folder included up to the cap. A path that leaves the brain's serving fence, or is
    gone, is skipped."""
    try:
        entries = agent_assets.doc(meta or {}).get('files') or []
    except Exception:  # noqa: BLE001
        entries = []
    suffixes = _main().readable_suffixes()
    documents = []
    for entry in entries:
        source_id = str(entry.get('path') or '').strip()
        if not source_id:
            continue
        try:
            resolved = _main().safe_serve_path(brain, source_id)
        except Exception:  # noqa: BLE001 - missing, or outside the brain
            continue
        if source_id.endswith('/') and resolved.is_dir():
            documents += _folder_documents(resolved, source_id)
        elif resolved.is_file() and resolved.suffix.lower() in suffixes:
            documents.append((source_id, resolved))
    return documents


def recall_prepare(brain, slug, memory_text=None, meta=None):
    """agent_recall.Prepared for one assistant, or None when recall is switched off or fails."""
    if not agent_recall.enabled():
        return None
    host = _main()
    try:
        if meta is None:
            meta = _read_md(host.agents_dir(brain) / f'{slug}.md')[0]
        if memory_text is None:
            memory_text = host.agent_memory(brain, slug)
        documents = recall_documents(brain, meta)
        return host.recall_engine().prepare(recall_scope(brain, slug), memory_text, documents)
    except Exception as exc:  # noqa: BLE001 - recall only saves tokens, the whole memory is safe
        print(f'[agent recall] {slug}: {type(exc).__name__}: {exc}', file=sys.stderr)
        return None


def recall_query(store, conv_sid, message) -> str:
    """The search text for one message of an assistant chat: the message, plus the owner's
    earlier messages when it is a short follow-up. Never raises."""
    earlier = []
    try:
        if store is not None and conv_sid:
            page = store.get_messages_page(conv_sid, limit=6, with_tools=False) or {}
            for msg in page.get('messages') or []:
                if msg.get('role') == 'user':
                    earlier.append(chat_recall.strip_block(str(msg.get('content') or '')))
    except Exception:  # noqa: BLE001
        earlier = []
    return agent_recall.query_for_turn(message, earlier)


def recall_status(root, slug) -> dict:
    """How the memory of an assistant gets into its prompt, shown on the owner's Learned tab.
    The owner opening that tab is a fine moment to enrich fresh passages too."""
    memory_text = _main().agent_memory(root, slug)
    status = {
        'mode': 'whole',
        'chars': len(memory_text),
        'passages': 0,
        'enriched': 0,
        'used': 0,
        'overflow': 0,
        'core_max': agent_recall.CORE_MAX,
    }
    prepared = recall_prepare(root, slug, memory_text)
    if prepared is None or not prepared.indexed:
        return status
    status.update(_main().recall_engine().index.stats(prepared.scope_key))
    status['chars'] = len(memory_text)
    status['mode'] = 'docs' if prepared.plan.whole else 'recall'
    status['overflow'] = prepared.plan.overflow_chars
    recall_enrich_soon()
    return status


def _turn_block(store, conv_sid, brain, user_text) -> str:
    """The [RECALLED MEMORY] block for a dashboard turn of an assistant chat, "" in other chats."""
    session = None
    if store is not None and conv_sid:
        session = store.get_session(conv_sid)
    persona = workflow_chat_glue.partner_of(session)
    if not persona or persona[0] != 'agent':
        return ''
    query = recall_query(store, conv_sid, user_text)
    return _main().recall_block(brain, persona[1], query)


def _tool_host(vault_root, slug):
    """For the naota_recall hub tool: (engine, Prepared or None) of assistant `slug`."""
    shared = _main().recall_engine()
    if not (_main().agents_dir(vault_root) / f'{slug}.md').is_file():
        return shared, None
    return shared, recall_prepare(vault_root, slug)


# Enrichment runs on the LIGHT background tier: a "learn-..." tag makes aux_engine.tier_for_tag
# choose the cheapest model the owner set up.
ENRICH_TAG = 'learn-agent-recall'
_enricher: dict = {'thread': None}


def _enrich_spec():
    """The background text model for enrichment; None when enrichment is off or unusable."""
    switch = str(os.getenv(agent_recall.ENV_ENRICH, '1')).strip().lower()
    if switch in ('0', 'false', 'no', 'off'):
        return None
    settings = cfgmod.read_settings() or {}
    if not (settings.get('agent_recall') or {}).get('enrich', True):
        return None
    try:
        spec = aux_engine.read_spec(settings, tag=ENRICH_TAG)
        verdict = aux_engine.availability(spec, settings)
    except Exception:  # noqa: BLE001
        return None
    if verdict and verdict[0]:
        return spec
    return None


def _enrich_pass() -> None:
    """Body of the enrichment thread: one pass over the passages still waiting."""
    try:
        spec = _enrich_spec()
        if spec is None or not _main().recall_engine().index.pending_enrichment(1):
            return

        def ask(system, prompt):
            return _main().text_call(system, prompt, ENRICH_TAG, spec=spec)

        _main().recall_engine().enrich_pending(ask)
    except Exception as exc:  # noqa: BLE001
        print(f'[agent recall enrich] {type(exc).__name__}: {exc}', file=sys.stderr)


def recall_enrich_soon():
    """Start enriching new passages in the background (write-time enrichment, design section 6).

    At most one daemon thread at a time, capped per day, on the brain's light model. Callers are
    both worker threads and the event loop, so no loop is needed; a turn never waits on it."""
    running = _enricher['thread']
    if running is not None and running.is_alive():
        return
    worker = threading.Thread(target=_enrich_pass, name='agent-recall-enrich', daemon=True)
    _enricher['thread'] = worker
    worker.start()


# ---- Agents learn from their own runs: the model PROPOSES, code WRITES (docs/22-tu-hoc) ----
# An agent used to edit its own MEMORY.md, kept in check only by a request to "just add lines".
# A weaker model would sooner or later rewrite the whole file, and a ban on deleting kept wrong
# lessons forever. Now the agent ends its output with `NAOTA_LESSON: ...` lines and code files
# them into one section, "## Bài học (tự học)", with a hard cap and a duplicate check. Whatever
# the owner wrote outside that section is never touched.
LESSONS_HEADER = '## Bài học (tự học)'
LESSONS_CAP = 15  # only the N newest lessons stay, so memory grows denser instead of longer
LESSON_LINE_RE = re.compile(r'^[ \t]*NAOTA_LESSON:[ \t]*(.+?)[ \t]*$', re.MULTILINE)


def _merge_memory_section(brain, slug, header, items, cap, key=None, refresh=False):
    """Merge bullet lines into one section of memory/agents/<slug>/MEMORY.md.

    Every writer goes through one guard: each line outside the self-learned Lessons section (the
    owner's own text, the owner rules) has to survive the merge. When even one would disappear
    the file stays as it was, since a lost lesson costs less than a lost owner rule."""
    if not items:
        return
    try:
        memory_file = _main().brain_memory_dir(brain) / 'agents' / slug / 'MEMORY.md'
        memory_file.parent.mkdir(parents=True, exist_ok=True)
        old_text = memory_file.read_text(encoding='utf-8') if memory_file.exists() else ''
        new_text = agent_rules.merge_bullets(
            old_text, header, items, cap=cap, key=key, refresh=refresh)
        dropped = agent_rules.missing_owner_lines(old_text, new_text, [LESSONS_HEADER])
        if dropped:
            print(f'[agent-memory] refused to write {header} for {slug}: '
                  f'{len(dropped)} owner line(s) would be lost', file=sys.stderr)
            return
        _main().atomic_write_text(memory_file, new_text.rstrip() + '\n')
    except Exception as exc:
        print(f'[agent-memory] could not update memory of {slug}: {exc}', file=sys.stderr)


def store_lessons(brain, slug, lessons):
    """File self-learned lessons in their own section; the rest of MEMORY.md is the owner's and
    stays byte for byte. Duplicates (compared without punctuation or case) merge into one, and
    only the newest LESSONS_CAP lines are kept.

    A lesson that shows up again is refreshed where it stands: it moves to the newest slot with
    its new evidence, so a lesson that keeps proving true is never pushed out by newer ones."""
    _merge_memory_section(brain, slug, LESSONS_HEADER, lessons, LESSONS_CAP,
                          key=lesson_format.dedup_text, refresh=True)


def store_owner_rules(brain, slug, rules):
    """File the owner's own rules under "## Luật chủ dặn": deduplicated, never capped and never
    rotated out. They once travelled the NAOTA_LESSON path and fell out of its 15-line window."""
    _merge_memory_section(brain, slug, agent_rules.OWNER_RULES_HEADER, rules, None)


def run_task_text(task) -> str:
    """The words the owner really typed, once the blocks Naota put in front are peeled off.

    A chat turn arrives wrapped in a recall block plus the dashboard's context blocks (UI
    context, open file, attachments). Logging all of it put old chat excerpts into
    agents/<slug>/runs/, and they came back later as new memories. If nothing is left after
    peeling, the original text is returned."""
    original = str(task or '')
    text = original
    try:
        # The blocks may come in either order: peel until the text stops changing (at most 4).
        for _ in range(4):
            peeled = share_render.chu_nguoi_go(chat_recall.strip_block(text.lstrip()))
            if peeled == text:
                break
            text = peeled
    except Exception:
        text = original
    return text or original


# ---- Partners page and the Naota Core card ----

# The routes the assistant editor loads (/agents, /agents/get, /skills, /settings) are a plain
# `def` on purpose. They only read files and settings, and as `async def` they would wait behind
# a busy chat turn on the event loop until the editor gave up. FastAPI runs a plain `def` in its
# thread pool instead.
@router.get('/agents')
def list_agents(brain: str = Query('brain'), prompt: int = Query(1), system: int = Query(0)):
    """`prompt=0` asks for the light list without system prompts.

    The default still includes them: an old dashboard cached in a browser fills its editor from this list, and an
    empty prompt there would be saved over the real one."""
    rows = _main().agents_index(brain, bool(prompt))
    # Only the Partners page sends system=1; pickers that need a real agent file never get Core.
    if system:
        rows = [_naota_core_entry(brain)] + rows
    return {'agents': rows}


def _last_chat_times(brain) -> dict:
    try:
        return _main().get_store().moc_cap_nhat_theo_kenh(_main().brain_keys(brain), 'agent:')
    except Exception:
        return {}


def _naota_core_entry(brain: str) -> dict:
    """The Naota Core row of GET /agents: listed first, with the system flags."""
    seen = _last_chat_times(brain)
    root = _brain_root(brain)
    entry = naota_core.list_entry(seen.get(naota_core.CHANNEL, 0), root=root)
    core_meta = naota_core.read_core(root)[0]
    entry['role'] = naota_core.role_text(core_meta, localefmt.chu)
    entry['avatar'] = agent_avatar.for_agent(core_meta, naota_core.SLUG)  # its face, or the default
    # The editor shows the pinned model ("" = follows the main model) and Core's own reasoning.
    settings = _model_settings()
    pin = _main().core_pin(settings)
    entry['model'] = pin.get('model') or ''
    entry['model_provider'] = pin.get('provider') or ''
    entry['reasoning'] = _main().core_reasoning(settings)
    core_auto_on(brain)
    return entry


_core_auto_brains: set = set()


def core_auto_on(brain: str) -> None:
    """Register Auto (Resonance) for Naota Core and switch it on, once per brain and process.
    The Core file is created here when missing, so the owner never has to do anything."""
    try:
        key = _main().brain_key(brain)
        if not key or key in _core_auto_brains:
            return
        naota_core.ensure_file(_brain_root(brain))
        store = _main().resonance_store()
        owner = resonance_store.Principal('owner', 'owner', key)
        record = store.agent(key, naota_core.SLUG)
        if record is None or not record.get('enabled'):
            if record is not None and record.get('status') == 'missing':
                store.agent_confirm(owner, record['agent_key'], True)
            store.agent_set_enabled(owner, naota_core.SLUG, True)
        _core_auto_brains.add(key)
    except Exception as exc:  # noqa: BLE001 - the Partners page has to load whatever happens
        print(f'[naota core auto] {type(exc).__name__}: {exc}', file=sys.stderr)


def core_refusal() -> JSONResponse:
    """The 403 for deleting, unpinning or re-tagging Naota Core, or giving its slug to a new
    agent. Picture, name, role, instructions, documents, skills and model stay editable."""
    message = localefmt.chu(
        'Naota Core là trợ lý hệ thống: không xoá hay bỏ ghim được. '
        'Mọi thứ khác sửa như một trợ lý thường.',
        'Naota Core is the system assistant: it cannot be deleted or unpinned. '
        'Everything else is edited like any other assistant.',
    )
    body = {'ok': False, 'code': 'system_assistant', 'error': message}
    return JSONResponse(body, status_code=403)


@router.post('/naota-core/session')
def naota_core_session(brain: str = Form('brain')):
    """Return (creating if needed) the brain's default Naota Core chat; deleted or archived ones stay gone."""
    host = _main()
    chat_id = naota_core.default_session(
        host.get_store(), host.brain_key(brain), same_brain=host.same_brain)
    return {'id': chat_id, 'channel': naota_core.CHANNEL}


@router.get('/naota-core/model')
def naota_core_model_get():
    """Model row of the Naota Core card: the pin (or the main model it follows) and what actually runs."""
    return _main().core_model_view(_model_settings())


@router.post('/naota-core/model')
async def naota_core_model_set(provider: str = Form(''), model: str = Form('')):
    """Pin Naota Core to a model from the Agents page; an empty provider means follow the main model. This writes the
    same pin as a Core chat's model bar, so both places always agree."""
    chosen = (provider or '').strip()
    if chosen and not _main().provider_def(chosen):
        message = localefmt.chu(f'provider không tồn tại: {chosen}',
                                f'provider does not exist: {chosen}')
        return JSONResponse({'ok': False, 'error': message}, status_code=400)
    await _set_core_pin(chosen, model)
    return {'ok': True, **_main().core_model_view(_model_settings())}


@router.get('/agents/get')
def agent_get(slug: str = Query(...), brain: str = Query('brain')):
    """One assistant including its system prompt (the editor's source, since the list is fetched without prompts).

    The file is resolved through `_agent_md_path` because the slug comes from the URL: joining something like
    `../../x` by hand would read outside the agents folder."""
    if naota_core.is_core_slug(slug):
        core_meta, core_body = naota_core.read_core(_brain_root(brain))
        entry = _naota_core_entry(brain)
        # The stored role, not the translated one, so saving unchanged keeps it as it was.
        entry['role'] = str(core_meta.get('role') or entry['role'])
        entry['chatgpt_voice'] = str(core_meta.get('chatgpt_voice') or '')
        entry['prompt'] = core_body
        return entry
    md = _main().agent_md_path(brain, slug)
    if not md:
        missing = localefmt.chu('Không tìm thấy trợ lý', 'Assistant not found')
        return JSONResponse({'error': missing}, status_code=404)
    meta, body = _read_md(md)
    return {
        'slug': slug,
        'name': meta.get('name', slug),
        'role': meta.get('role', ''),
        'skills': meta.get('skills', []) or [],
        'model': meta.get('model', ''),
        **_main().agent_tag_fields(meta),
        'model_provider': meta.get('model_provider', ''),
        'chatgpt_voice': meta.get('chatgpt_voice', ''),
        'reasoning': _main().agent_reasoning(meta),
        'prompt': body,
        'pinned': bool(meta.get('pinned')),
        'avatar': agent_avatar.for_agent(meta, slug),
    }


def _given(value):
    """A form field as str, or None when it was not sent. Called straight from tests or internal
    code, the defaults are still Form objects, which count as not sent."""
    return value if isinstance(value, str) else None


def _next_free_slug(folder: Path, slug: str) -> str:
    """The first "<slug>-N", N from 2 up, that no agent file uses yet."""
    number = 2
    while (folder / f'{slug}-{number}.md').is_file():
        number += 1
    return f'{slug}-{number}'


def _tags_for_save(previous, tags, group):
    """The tag list a save stores. The editor has no tag box (tags are set from the Partners
    list): a missing `tags` keeps the stored ones, over-limit ones included, and a JSON `tags`
    replaces them. An old client's `group` never squashes several tags into one."""
    requested = agent_tags.parse_list(tags)
    if requested is not None:
        if group is not None:
            raise agent_tags.TagError('group_and_tags')
        return agent_tags.normalize_tags(requested)
    kept = agent_tags.tags_of(previous)
    if group is None:
        return kept
    return agent_tags.from_old_group(kept, group)


async def _save_core_model(brain, model, model_provider, reasoning, level_ok) -> None:
    """Naota Core is saved through the same form, but its model goes to the Core pin (the one its
    chat's model chip shows) and its reasoning level to settings, never into its file."""
    naota_core.ensure_file(_brain_root(brain))
    provider = (model_provider or '').strip()
    usable = provider and (model or '').strip() and _main().provider_def(provider)
    await _set_core_pin(provider if usable else '', model)
    if level_ok:
        await asyncio.to_thread(cfgmod.update_settings, {'model': {'core_reasoning': reasoning}})


@router.post('/agents')
async def save_agent(
    name: str = Form(...),
    role: str = Form(''),
    skills: str = Form(''),
    model: str = Form(''),
    slug: str = Form(''),
    prompt: str = Form(''),
    brain: str = Form('brain'),
    model_provider: str = Form(""),
    group: str = Form(None),
    avatar_shape: str = Form(None),
    avatar_palette: str = Form(None),
    avatar_color: str = Form(None),
    avatar_eye: str = Form(None),
    avatar_eye_color: str = Form(None),
    avatar_eye_size: str = Form(None),
    avatar_image: str = Form(None),
    tags: str = Form(None),
    reasoning: str = Form(None),
    chatgpt_voice: str = Form(None),
):
    # No slug means a new assistant. Its file takes the name without accents ("Mây Work" ->
    # may-work.md); older accented files still work through skill_router.valid_file_slug. A new
    # one over an existing file is refused with 409 and a free slug, so no assistant is silently
    # replaced.
    host = _main()
    is_new = not (slug or '').strip()
    slug = slug or host.ascii_slug(name)
    if not skill_router.stays_in_folder(slug):
        # It becomes part of a file name; unchecked, `../x` would write a file elsewhere.
        return JSONResponse({'ok': False, 'error': localefmt.chu('slug không hợp lệ', 'invalid slug')},
                            status_code=400)
    is_core = naota_core.is_core_slug(slug)
    if is_new and is_core:
        return core_refusal()  # the system assistant's slug is never free for a new agent
    level_ok = isinstance(reasoning, str) and reasoning in engine.REASONING_LEVELS
    if is_core:
        await _save_core_model(brain, model, model_provider, reasoning, level_ok)
        model = model_provider = ''
        reasoning, level_ok = None, False
    skill_names = [part.strip() for part in re.split(r'[,\n]', skills) if part.strip()]
    # model_provider names the vendor of the model, since one model name can exist at two
    # vendors. A value Naota does not know (old client, typed by hand) is stored as "", and
    # _agent_model_provider then infers the vendor.
    provider_id = (model_provider or '').strip()
    # Voice: "" is the shared voice; not sent at all (old clients) keeps the stored one.
    voice = _given(chatgpt_voice)
    if voice is not None:
        voice = voice.strip()
    if voice and voice not in voice_live.CHATGPT_VOICES:
        return JSONResponse({'ok': False, 'error': 'Unsupported ChatGPT Live voice'},
                            status_code=400)
    folder = host.agents_dir(brain)
    md_path = folder / f'{slug}.md'
    tags, group, avatar_image = _given(tags), _given(group), _given(avatar_image)
    # A brand new assistant left on "Default" gets a model that fits its job, picked from what
    # this machine can run. Picking "Default" again on a later edit keeps "Default".
    picked_model = {}
    if is_new and not is_core and not (model or '').strip():
        draft_tags = []  # bad tags are refused by the locked save below, with its own message
        if tags:
            with contextlib.suppress(agent_tags.TagError):
                draft_tags = agent_tags.parse_list(tags) or []
        profile = {
            'name': name,
            'slug': slug,
            'role': role,
            'group': group or '',
            'tags': draft_tags,
            'skills': skill_names,
            'reasoning': _given(reasoning) or '',
        }
        picked_model = await asyncio.to_thread(host.auto_agent_model, profile, prompt or '')
    avatar_fields = (avatar_shape, avatar_palette, avatar_color, avatar_eye, avatar_eye_color,
                     avatar_eye_size, avatar_image)

    def write_locked():
        # Read the old file and write the new one under the lock the tag routes take, in a worker
        # thread, so a tag change made meanwhile is not lost to this form's older snapshot.
        with _meta_lock():
            exists = md_path.is_file()
            if is_new and exists:
                message = localefmt.chu(
                    f'Đã có trợ lý mang tên tệp {slug}. Đổi tên trợ lý mới, '
                    'hoặc sửa trợ lý đang có.',
                    f'An assistant with file name {slug} already exists. '
                    'Rename the new one, or edit the existing one.',
                )
                taken = {'ok': False, 'code': 'slug_taken',
                         'suggest': _next_free_slug(folder, slug), 'error': message}
                return JSONResponse(taken, status_code=409)
            if exists and brain_paths.header_unreadable(md_path):
                # Its fields read as none now; saving would drop every one the form does not show.
                return brain_paths.header_refusal()
            previous = _read_md(md_path)[0] if exists else None
            try:
                avatar = agent_avatar.for_save(previous, slug, *avatar_fields)
            except ValueError as exc:
                return JSONResponse({'error': str(exc)}, status_code=400)
            try:
                chosen_tags = _tags_for_save(previous, tags, group)
            except agent_tags.TagError as exc:
                code = str(exc)
                return host.tag_refusal(code, 409 if code == 'stale_client' else 400)
            # Start from the stored frontmatter, so keys this form does not know (pinned, later
            # additions) survive the save.
            front = dict(previous or {})
            if level_ok:
                front["reasoning"] = reasoning
            front.update(
                type='agent',
                name=name,
                slug=slug,
                role=role,
                skills=skill_names,
                model=model,
                avatar=avatar,
                model_provider=host.stored_provider(provider_id),  # "" = the CLI default
                updated=host.today(),
            )
            if voice is not None:
                front['chatgpt_voice'] = voice
            if is_core:
                front['system'] = True  # saving never demotes the system assistant
            front.update(picked_model)
            agent_tags.write_tags(front, chosen_tags)
            _write_md(md_path, front, prompt.strip() or role)
            saved = {'ok': True, 'slug': slug, 'tags': chosen_tags}
            if picked_model:
                saved['auto_model'] = picked_model
            return saved

    return await asyncio.to_thread(write_locked)


def _retire_resonance_key(brain, slug):
    """Retire a deleted agent's Resonance key and return the record, or None.

    A new agent with the same name is another agent and has to be switched on again, while old
    goals and sessions keep the old key. Without a store there is nothing to retire, and none is
    created just for this."""
    host = _main()
    state_file = Path(cfgmod.STATE_DIR) / 'resonance.sqlite3'
    if not (host.resonance_store_loaded() or state_file.is_file()):
        return None
    owner = resonance_store.Principal('owner', 'owner', host.brain_key(brain))
    store = host.resonance_store()
    retired = store.agent_retire(owner, slug)
    if retired:
        # Its useful-signal records are voided so they leave no effect behind.
        agent_pulse.void_agent(store, retired['agent_key'])
    return retired


@router.post('/agents/delete')
async def delete_agent(slug: str = Form(...), brain: str = Form('brain')):
    # The slug turns into a file name, so it is checked first: `../x` must not delete elsewhere.
    if not skill_router.valid_file_slug(slug):
        return JSONResponse({'ok': False, 'error': 'slug không hợp lệ'}, status_code=400)
    if naota_core.is_core_slug(slug):
        return core_refusal()
    teams = _main().team_api()

    def remove_file():
        # Find and unlink under the agent write lock, in a worker: a pending tag or form write
        # finishes first, and anything later finds no file and does not bring it back. The team
        # guard is held too, so a team turn being applied cannot write a lesson into it.
        with teams.guard(), _meta_lock():
            found = agent_file(brain, slug)
            if found:
                found.unlink()

    await asyncio.to_thread(remove_file)
    try:
        await asyncio.to_thread(_main().clear_agent_chat_pins, brain, slug)
    except Exception as exc:  # noqa: BLE001 - a stale pin only matters if the name comes back
        print(f'[agent chat pin] {type(exc).__name__}: {exc}', file=sys.stderr)
    try:
        retired = _retire_resonance_key(brain, slug)
        if retired and teams.exists():
            # Every team of the brain now sees the member as agent_gone (handled like a removal),
            # applied under the team guard in a worker. No team store means none is created.
            team_root, gone_key = _main().brain_key(brain), retired['agent_key']

            def mark_gone():
                for left in teams.service.agent_deleted(team_root, gone_key, by='host'):
                    teams.room.control.member_left(left['team_id'], gone_key)

            await asyncio.to_thread(mark_gone)
    except Exception as exc:  # noqa: BLE001
        print(f'[resonance agent retire] {type(exc).__name__}: {exc}', file=sys.stderr)
    return {'ok': True}


# ---- Documents and links attached to one assistant ----
# These mirror the project routes (`/projects/{id}/files...`) and the chat routes
# (`/sessions/{id}/assets/...`) on purpose, because the dashboard draws all three with one
# drawer. An assistant is a file inside a brain, so every call here also carries `brain`.

def agent_file(brain: str, slug: str):
    """The assistant's `<slug>.md`, or None. An accented name is tried in both Unicode forms:
    macOS keeps file names decomposed (NFD), the browser sends composed text (NFC), and the two
    look the same while comparing unequal."""
    if naota_core.is_core_slug(slug):
        # Each brain has a real Naota Core file, created from the platform definition on demand.
        return naota_core.ensure_file(_brain_root(brain))
    folder = _main().agents_dir(brain)
    spellings = [slug]
    for form in ('NFC', 'NFD'):
        variant = unicodedata.normalize(form, slug)
        if variant not in spellings:
            spellings.append(variant)
    for spelling in spellings:
        candidate = folder / f'{spelling}.md'
        if candidate.is_file():
            return candidate
    return None


def edit_agent_assets(brain: str, slug: str, change):
    """Load the assistant, let `change(meta)` return (new meta, result), write it back.
    Returns (result, error response).

    Each add, remove and pin route shares these steps, done under the agent write lock, in a worker:
    a delete waiting for the lock is not undone, and a tag edit made meanwhile is not lost."""
    with _meta_lock():
        md = _main().agent_md_path(brain, slug)
        if not md:
            return None, JSONResponse({'error': 'not found'}, status_code=404)
        meta, body = _read_md(md)
        try:
            new_meta, result = change(meta)
        except ValueError as exc:
            return None, JSONResponse({'error': str(exc)}, status_code=400)
        _write_md(md, new_meta, body)
    return result, None


def add_agent_document(brain: str, slug: str, rel: str, name: str = ''):
    """Attach a brain file to an Agent's Documents (chatbot_runtime.learn_from_owner uses it). The
    same path twice stays one entry. ValueError when the agent is gone or the path leaves the
    brain."""
    target = _main().asset_target(brain, rel)
    if not target or target[2]:
        raise ValueError('no such file')
    stored, shown = target[0], target[1]
    _, error = edit_agent_assets(
        brain, slug, lambda meta: agent_assets.them_file(meta, stored, name or shown))
    if error is not None:
        raise ValueError('agent not found or full')


async def _edit_in_worker(brain, slug, change):
    return await asyncio.to_thread(edit_agent_assets, brain, slug, change)


@router.get('/agents/{slug}/assets')
async def agent_assets_list(slug: str, brain: str = Query('brain')):
    md = _main().agent_md_path(brain, slug)
    if not md:
        return JSONResponse({'error': 'not found'}, status_code=404)
    meta = _read_md(md)[0]
    attached = agent_assets.doc(meta)
    return {
        'ok': True,
        'slug': slug,
        'name': meta.get('name', slug),
        'files': attached['files'],
        'links': attached['links'],
        'repos': agent_assets.repos(meta),
    }


@router.post('/agents/{slug}/assets/files')
async def agent_assets_add_file(slug: str, path: str = Form(...), name: str = Form(''),
                                brain: str = Form('brain')):
    # The path is checked before it reaches the frontmatter, so nothing outside the brain is ever
    # stored. A folder is fine (kept with a trailing "/"); the empty path, the browse ceiling
    # itself, fails the check.
    try:
        target = _main().asset_target(brain, path)
    except ValueError as exc:
        return JSONResponse({'error': str(exc)}, status_code=400)
    if not target:
        return _main().asset_missing()
    stored, shown, is_dir = target
    new_id, error = await _edit_in_worker(
        brain, slug, lambda meta: agent_assets.them_file(meta, stored, name or shown))
    if error:
        return error
    return {'ok': True, 'id': new_id, 'dir': is_dir}


@router.post('/agents/{slug}/assets/files/{file_id}/delete')
async def agent_assets_del_file(slug: str, file_id: str, brain: str = Form('brain')):
    """Detach the file from the assistant; the file on disk stays (see agent_assets.go_file)."""
    removed, error = await _edit_in_worker(
        brain, slug, lambda meta: agent_assets.go_file(meta, file_id))
    return error or {'ok': bool(removed)}


@router.post('/agents/{slug}/assets/files/{file_id}/pin')
async def agent_assets_pin_file(slug: str, file_id: str, pinned: str = Form('1'),
                                brain: str = Form('brain')):
    want = _main().form_flag_on(pinned)
    changed, error = await _edit_in_worker(
        brain, slug, lambda meta: agent_assets.ghim_file(meta, file_id, want))
    return error or {'ok': bool(changed), 'pinned': want}


@router.post('/agents/{slug}/assets/links')
async def agent_assets_add_link(slug: str, url: str = Form(...), label: str = Form(''),
                                brain: str = Form('brain')):
    link = (url or '').strip()
    # As with project links only http(s) is taken, so `javascript:` or `file:` never becomes a
    # clickable entry.
    if not re.match(r'^https?://', link, re.I):
        message = localefmt.chu('URL phải bắt đầu bằng http:// hoặc https://',
                                'The URL must start with http:// or https://')
        return JSONResponse({'error': message}, status_code=400)
    new_id, error = await _edit_in_worker(
        brain, slug, lambda meta: agent_assets.them_link(meta, link, label))
    return error or {'ok': True, 'id': new_id}


@router.post('/agents/{slug}/assets/describe')
async def agent_assets_describe(slug: str, kind: str = Form(...), ref: str = Form(...),
                                description: str = Form(''), brain: str = Form('brain')):
    """Save a one-line note on what an attached file (`ref` = stored path) or link (`ref` = URL) contains. It lives in
    the assistant's file beside the entry, so it moves with the assistant."""
    blocked = _main().project_text_refused(description)
    if blocked:
        return blocked
    found, error = await _edit_in_worker(
        brain, slug, lambda meta: agent_assets.describe(meta, kind, ref, description))
    if error:
        return error
    if not found:
        return JSONResponse({'error': 'not found'}, status_code=404)
    return {'ok': True}


@router.post('/agents/{slug}/assets/links/{link_id}/delete')
async def agent_assets_del_link(slug: str, link_id: str, brain: str = Form('brain')):
    removed, error = await _edit_in_worker(
        brain, slug, lambda meta: agent_assets.go_link(meta, link_id))
    return error or {'ok': bool(removed)}


@router.post('/agents/{slug}/assets/links/{link_id}/pin')
async def agent_assets_pin_link(slug: str, link_id: str, pinned: str = Form('1'),
                                brain: str = Form('brain')):
    want = _main().form_flag_on(pinned)
    changed, error = await _edit_in_worker(
        brain, slug, lambda meta: agent_assets.ghim_link(meta, link_id, want))
    return error or {'ok': bool(changed), 'pinned': want}


def repo_names_from_form(raw: str) -> list:
    """The repo picker sends full names separated by commas (team-github.js)."""
    return [piece.strip() for piece in str(raw or '').split(',') if piece.strip()]


async def prepare_repos(brain: str, have: list, names: list):
    """The repo list to store for a project or an assistant: names already attached stay as they
    are, new ones are checked and cloned (github_repos.prepare) so a chat only has to add a
    worktree. Returns (names, error or None)."""
    import github_repos

    attached = {known.lower() for known in have}
    kept = [n for n in names if n.lower() in attached]
    fresh = [n for n in names if n.lower() not in attached]
    root = str(_brain_root(brain))
    try:
        cloned = await asyncio.to_thread(github_repos.prepare, brain, root, fresh)
    except github_repos.RepoError as exc:
        return None, JSONResponse({'ok': False, 'error': str(exc)}, status_code=400)
    return kept + cloned, None


def _repo_rows(brain: str, slug: str):
    """The assistant's repo rows, None when it does not exist. Reads a file: run it in a thread."""
    md = _main().agent_md_path(brain, slug)
    if not md:
        return None
    return agent_assets.repos(_read_md(md)[0])


@router.post('/agents/{slug}/assets/repos')
async def agent_assets_set_repos(slug: str, repos: str = Form(''), brain: str = Form('brain')):
    """Replace the assistant's GitHub repos. Each private chat with it picks them up on its next turn, on the chat's own
    branch; removing one only drops it from the list, chats that already have it keep it."""
    current = await asyncio.to_thread(_repo_rows, brain, slug)
    if current is None:
        return JSONResponse({'error': 'not found'}, status_code=404)
    wanted = repo_names_from_form(repos)
    limit = agent_assets.REPOS_MAX
    if len(wanted) > limit:
        message = localefmt.chu(f'Mỗi trợ lý chỉ gắn được tối đa {limit} repository',
                                f'Each assistant can have at most {limit} repositories')
        return JSONResponse({'ok': False, 'error': message}, status_code=400)
    attached = [row['full_name'] for row in current]
    final, problem = await prepare_repos(brain, attached, wanted)
    if problem:
        return problem
    changes, error = await _edit_in_worker(
        brain, slug, lambda meta: agent_assets.set_repos(meta, final))
    if error:
        return error
    rows = await asyncio.to_thread(_repo_rows, brain, slug)
    return {'ok': True, 'repos': rows or [], **(changes or {})}


# ---- Skills ----

def skills_index(brain):
    return _main().skills_index(brain)


@router.get('/skills')  # a plain def, see the note above list_agents
def list_skills(brain: str = Query('brain')):
    return {'skills': skills_index(brain)}


def _invalid_slug():
    return JSONResponse({'error': localefmt.chu('slug không hợp lệ', 'invalid slug')},
                        status_code=400)


def _skill_missing():
    return JSONResponse({'error': localefmt.chu('Không tìm thấy skill', 'Skill not found')},
                        status_code=404)


def _same_skill(first: Path, second: Path) -> bool:
    """Whether two skill folders hold the same files. Of SKILL.md only the body counts: the mirror kept for
    Claude Code shortens the description."""

    def content(folder):
        files = {}
        for item in folder.rglob('*'):
            if item.is_file():
                name = item.relative_to(folder).as_posix()
                files[name] = _read_md(item)[1] if name == 'SKILL.md' else item.read_bytes()
        return files

    try:
        return content(first) == content(second)
    except OSError:
        return False


def _adopt_oldest(root, slug: str) -> None:
    """Move <brain>/.agents/<slug>, the oldest place, into skills/ before it is switched or edited: those only
    work on skills/. A copy already there wins and nothing moves."""
    oldest, home = Path(root) / '.agents' / slug, Path(root) / 'skills'
    if not (oldest / 'SKILL.md').is_file() or (home / slug).exists() or (home / '.disabled' / slug).exists():
        return
    with contextlib.suppress(OSError):
        home.mkdir(parents=True, exist_ok=True)
        oldest.rename(home / slug)


def _make_room(target: Path, disabled: Path) -> None:
    """Clear the place a skill folder is about to move to. A different skill standing there is kept as a
    switched-off "<slug>-2", so the owner still sees it and decides."""
    number = 2
    while (disabled / f'{target.name}-{number}').exists() or (
            disabled.parent / f'{target.name}-{number}').exists():
        number += 1
    disabled.mkdir(parents=True, exist_ok=True)
    target.rename(disabled / f'{target.name}-{number}')


@router.post('/skills/toggle')
async def skill_toggle(slug: str = Form(...), enabled: str = Form(...),
                       brain: str = Form('brain')):
    """Enable or disable a skill by moving its folder between <brain>/skills/<slug> and skills/.disabled/<slug>, then
    bring the .claude/skills mirror in line (enable copies, disable removes) so native Claude in the brain agrees.

    Both directions call mirror_skills again. Disabling must refresh it too: a rename keeps mtime and size, so without
    a refresh in the disabled state, re-enabling restores the exact tree signature the mirror cache remembered and the
    copy removed here would never come back until a restart (see the off/on sequence in test_system_sync.py)."""
    turn_on = enabled in ('1', 'true', 'True', 'on')
    if not skill_router.valid_slug(slug):  # one segment only: rmtree and rename use it below
        return _invalid_slug()
    root = _brain_root(brain)
    with contextlib.suppress(Exception):
        system_sync.migrate_brain(root)  # an old brain's .claude/skills moves into skills/ first
    _adopt_oldest(root, slug)
    base = _main().skills_dir(brain)
    live, parked = base / slug, base / '.disabled' / slug
    source, target = (parked, live) if turn_on else (live, parked)
    if not source.is_dir():
        if target.is_dir():
            return {'ok': True}  # already where it was asked to be
        return _skill_missing()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if await asyncio.to_thread(_same_skill, source, target):
                shutil.rmtree(target)
            else:
                _make_room(target, base / '.disabled')
        source.rename(target)
        if not turn_on:
            native = Path(root) / '.claude' / 'skills' / slug
            if native.is_dir():
                shutil.rmtree(native)  # native Claude has to stop loading it
            await asyncio.to_thread(_main().suspend_skill, brain, slug)
        system_sync.mirror_skills(root)
    except Exception as exc:
        return JSONResponse({'error': str(exc)}, status_code=500)
    return {'ok': True}


def _parked_skill_file(root, slug):
    """SKILL.md of a disabled skill (Disabled skills can still be opened and edited), or None."""
    for base in ('skills', '.claude/skills'):
        candidate = Path(root) / base / '.disabled' / slug / 'SKILL.md'
        if candidate.is_file():
            return candidate
    return None


@router.get('/skills/get')
def skill_get(slug: str = Query(...), brain: str = Query('brain')):
    if not skill_router.valid_slug(slug):
        return _invalid_slug()
    root = _brain_root(brain)
    # Enabled copies first, the canonical folder ahead of the mirror.
    skill_md = skill_router.resolve_skill_file(root, slug) or _parked_skill_file(root, slug)
    if not skill_md or not skill_md.is_file():
        return _skill_missing()
    meta, body = _read_md(skill_md)
    return {
        'slug': slug,
        'name': meta.get('name', slug),
        'description': meta.get('description', ''),
        'group': meta.get('group') or 'Chung',
        'body': body,
    }


@router.post('/skills')
async def save_skill(name: str = Form(...), description: str = Form(''),
                     group: str = Form('Chung'), body: str = Form(''), slug: str = Form(''),
                     brain: str = Form('brain')):
    """Create or update <brain>/skills/<slug>/SKILL.md (group goes to the frontmatter), then refresh the .claude/skills
    mirror so native Claude in the brain sees it immediately."""
    is_new = not (slug or '').strip()
    slug = (slug or _main().ascii_slug(name)).strip()
    if not skill_router.valid_slug(slug):
        bad_name = localefmt.chu('Tên skill không hợp lệ', 'Invalid skill name')
        return JSONResponse({'error': bad_name}, status_code=400)
    # The router cuts descriptions at SKILL_DESC_MAX, so one that is too long is refused here,
    # before any folder is created, rather than shortened without a word at run time.
    description_error = skill_router.validate_description(description)
    if description_error:
        return JSONResponse({'error': description_error}, status_code=400)
    root = _brain_root(brain)
    # Both sync steps are best effort; the SKILL.md written between them is what counts.
    with contextlib.suppress(Exception):
        system_sync.migrate_brain(root)  # bring an old brain to skills/ before writing
    _adopt_oldest(root, slug)
    home = _main().skills_dir(brain)
    # A disabled skill stays disabled when edited (no stray second copy); a new one starts on.
    parked = home / '.disabled' / slug
    folder = parked if parked.is_dir() else home / slug
    skill_md = folder / 'SKILL.md'
    if is_new and skill_md.is_file():
        # Two skills of one name share a folder: the new one would silently replace the old one.
        taken = localefmt.chu(
            f'Đã có kỹ năng mang tên thư mục {slug}. Đổi tên kỹ năng mới, hoặc sửa kỹ năng đang có.',
            f'A skill with folder name {slug} already exists. Rename the new one, or edit the existing one.')
        return JSONResponse({'ok': False, 'code': 'slug_taken', 'error': taken}, status_code=409)
    # The form shows three keys. Every other one (translations, license, allowed-tools, the owner's
    # learn_lock) is carried over instead of being quietly dropped by the save.
    front = dict(_read_md(skill_md)[0] or {})
    if brain_paths.header_unreadable(skill_md):
        front = memory_control.header_by_lines(skill_md) or {}
        if not front:
            return brain_paths.header_refusal()
    front.update(name=name, description=description, group=(group or 'Chung').strip())
    folder.mkdir(parents=True, exist_ok=True)
    _write_md(skill_md, front, body or f'# {name}\n\n{description}')
    with contextlib.suppress(Exception):
        system_sync.mirror_skills(root)  # the mirror skips disabled skills
    return {'ok': True, 'slug': slug}


def _skill_copies(root: Path, slug: str) -> list:
    """Every folder a copy of the skill may live in: canonical (on and off), the .claude mirror
    (on and off) and the legacy .agents folder."""
    copies = []
    for base in (root / 'skills', root / '.claude' / 'skills'):
        copies += [base / slug, base / '.disabled' / slug]
    copies.append(root / '.agents' / slug)
    return copies


@router.post('/skills/delete')
async def delete_skill(slug: str = Form(...), brain: str = Form('brain')):
    if system_sync.is_system_skill(slug):
        message = localefmt.chu(
            'Skill hệ thống của NAOTA - không xoá được (đi theo phiên bản app, xoá cũng tự cài '
            'lại khi cập nhật). Muốn ngừng dùng thì TẮT skill (bỏ tích).',
            'This is a NAOTA system skill and cannot be deleted (it ships with the app version '
            'and would reinstall itself on update). To stop using it, turn the skill OFF '
            '(untick it).',
        )
        return JSONResponse({'error': message}, status_code=400)
    if not skill_router.valid_slug(slug):
        return _invalid_slug()
    found = [folder for folder in _skill_copies(Path(_brain_root(brain)), slug)
             if folder.is_dir()]
    for folder in found:
        try:
            shutil.rmtree(folder)
        except Exception as exc:
            return JSONResponse({'error': str(exc)}, status_code=500)
    if not found:
        return _skill_missing()
    await asyncio.to_thread(_main().suspend_skill, brain, slug)
    return {'ok': True}


@router.post('/skills/group')
async def skill_set_group(slug: str = Form(...), group: str = Form(...),
                          brain: str = Form('brain')):
    """Move one skill into another group; only its `group` key changes, the body stays."""
    if not skill_router.valid_slug(slug):
        return _invalid_slug()
    skill_file = skill_router.resolve_skill_file(_brain_root(brain), slug)
    if not skill_file or not skill_file.is_file():
        return JSONResponse({'error': localefmt.chu('Không tìm thấy', 'Not found')},
                            status_code=404)
    if brain_paths.header_unreadable(skill_file):
        return brain_paths.header_refusal()
    front, body = _read_md(skill_file)
    front['group'] = (group or 'Chung').strip()
    _write_md(skill_file, front, body)
    with contextlib.suppress(Exception):
        system_sync.mirror_skills(_brain_root(brain))
    return {'ok': True}


def register(app, deps: StudioDeps) -> None:
    """Mount the studio routes and hook assistant recall into agent_recall.

    The two agent_recall hooks used to be set while main.py was being imported, at this same
    point, so they keep their place."""
    _wiring['deps'] = deps
    agent_recall.set_turn_hook(_turn_block)
    agent_recall.set_host(_tool_host)
    app.include_router(router)
