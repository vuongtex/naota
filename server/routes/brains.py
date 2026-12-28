"""Brain routes: chat uploads waiting in staging, the vault layout, and the brains themselves.

Moved out of main.py. It covers four things that all start from "which brain folder":

- `/upload/raw` and `/ingest-upload`: a file pasted into the chat sits in staging until the
  background engine turns it into a source note (`POST /upload` itself stayed in main.py).
- the standard brain layout: `/vault/check`, `/vault/init`, `/brain/migrate`, and the scaffold
  every new or default brain gets at start-up.
- the brain list: `GET /brains` with its cached note counts, then create, rename, delete,
  choose the default, and what a deletion would cut off (`/brains/ties`).
- small saved orders of the UI: the brain picker, tag lists, mascot menu, projects and pins.

Nothing here imports main. main.py hands in `BrainsDeps`, mostly as lambdas, so a test that
replaces `main.BRAINS_DIR`, `main._brain_root`, `main._count_md` or `main._BRAINS_MD_CAP` still
reaches the code below."""

import asyncio
import json
import os
import re
import shutil
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager, suppress
from mimetypes import guess_type
from pathlib import Path
from threading import Lock
from typing import Any, NamedTuple

from fastapi import APIRouter, Form, Query
from fastapi.responses import FileResponse, JSONResponse

import backup_github
import brain_ident
import brain_label
import brain_order
import brain_seed_i18n
import chatbot_store
import config
import default_brain
import git_brain
import image_thumb
import localefmt
import system_sync

api = APIRouter()


class BrainsDeps(NamedTuple):
    """What the brain routes borrow from main.py, each read at call time."""

    staging_dir: Callable[[], Path]  # main.STAGING
    brains_dir: Callable[[], Any]  # main.BRAINS_DIR, as main holds it (usually a str)
    legacy_brain_path: Callable[[], str]  # main.BRAIN_PATH, the pre-BRAINS_DIR location
    project_root: Callable[[], Path]
    default_brain_dir: Callable[[], Path]  # main._default_brain_dir()
    brain_root: Callable[[str], str]  # main._brain_root(brain)
    managed_brain_dir: Callable[[str], Any]  # Path of a brain inside BRAINS_DIR, or None
    resolve_subfolder: Callable[[str, str, str], str]
    sanitize_filename: Callable[[str], str]
    csp_guard: Callable[[Any, Any], Any]  # main._csp_neu_chay_script
    ingest_engine: Callable[[], Any]  # the background runner an ingest uses
    brain_memory_dir: Callable[[str], Any]
    rebuild_index: Callable[[str], Any]  # main.rebuild_naota_index
    paths_changed: Callable[[], None]
    count_md: Callable[[str, int], int]
    note_cap: Callable[[], int]  # main._BRAINS_MD_CAP
    brain_error: Callable[[str, str, int], JSONResponse]
    store: Callable[[], Any]  # main.get_store()
    loops: Callable[[], Any]  # main.loop_feature
    reminders: Callable[[], Any]  # main.reminders_feature
    run_backup: Callable[[], Any]  # main._do_backup()


_wired: dict = {}


def _deps() -> BrainsDeps:
    return _wired['deps']


def _refuse(vi: str, en: str, status: int) -> JSONResponse:
    return _deps().brain_error(vi, en, status)


def _brain_paths_changed() -> None:
    """Tell main the set of brain folders changed (new, deleted, new default), so its kept
    lookups are dropped at once."""
    _deps().paths_changed()


def _settings() -> dict:
    return config.read_settings() or {}


def _resolved(path: Path, fallback=None):
    """path.resolve(), or `fallback` when the file system refuses (OSError)."""
    try:
        return path.resolve()
    except OSError:
        return fallback


@contextmanager
def _logged(prefix: str):
    """Swallow any failure of the block and print it to stderr after `prefix`."""
    try:
        yield
    except Exception as exc:
        print(f'{prefix}{exc}', file=sys.stderr)


# ---- staging: files pasted into the chat ----


def staged_file(name: str) -> Path:
    """Map the bare name of a staged upload to its absolute path; ValueError for anything else.

    The name is screened as text first (no separator, NUL or dot name), then the file system
    decides: once resolved the file has to sit directly inside staging, which also rules out a
    symlink leading elsewhere, ".." tricks and odd Windows spellings."""
    refusal = localefmt.chu('Tên file không hợp lệ', 'Invalid file name')
    asked = str(name or '').strip()
    if asked in {'', '.', '..'} or any(ch in asked for ch in '/\\\x00'):
        raise ValueError(refusal)
    staging_root = Path(_deps().staging_dir()).resolve()
    target = (staging_root / asked).resolve()
    if target.parent != staging_root:
        raise ValueError(refusal)
    return target


@api.get('/upload/raw')
async def upload_raw(name: str = Query(...), dl: int = Query(0), thumb: int = Query(0)):
    """Serve a file just pasted or uploaded into the chat, straight from staging.

    The message bubble first shows such an image through `URL.createObjectURL`, which lives only in that tab and
    is revoked after sending: the picture broke at once, vanished on reload and could not be zoomed. With this
    route the bubble points at the file on the server like any other chat image.

    Staging is a waypoint, not storage: `media_gc.sweep_staging` clears it after `staging_days` (3 by default).
    This route then answers 404 on purpose and the dashboard draws an "image no longer available" frame instead of
    a broken one."""
    try:
        path = staged_file(name)
    except ValueError as bad:
        return JSONResponse({'error': str(bad)}, status_code=400)
    if not path.is_file():
        expired = localefmt.chu(
            'File tạm đã hết hạn hoặc đã được dọn', 'The temporary file expired or was cleaned up')
        return JSONResponse({'error': expired}, status_code=404)
    if dl:
        return FileResponse(str(path), filename=path.name)
    small = await image_thumb.small_copy(path) if thumb == 1 else None  # the picture inside the bubble
    if small:
        return FileResponse(str(small), media_type='image/webp',
                            headers={'X-Content-Type-Options': 'nosniff'})
    media_type = guess_type(path.name)[0]
    inline = FileResponse(str(path), media_type=media_type or 'application/octet-stream')
    inline.headers.update({'Content-Disposition': 'inline', 'X-Content-Type-Options': 'nosniff'})
    # The same script guard as every other served file: main's _csp_neu_chay_script(inline, media_type).
    return _deps().csp_guard(inline, media_type)


def _ingest_instructions(kind, staged, sources, attachments, slug, name) -> str:
    """What the background engine is told to do with one staged file."""
    if kind == 'image':
        steps = (
            f'File ẢNH vừa tải lên nằm ở: {staged}',
            'Hãy:',
            '1) Đọc và HIỂU KỸ ảnh (chữ trong ảnh, số liệu, biểu đồ, sơ đồ, ý chính).',
            f'2) Tạo file Markdown tại folder "{sources}" tên "{slug}.md" gồm:',
            '   - frontmatter: type: source, source_kind: screenshot, status: unprocessed,'
            f' created (hôm nay), original: {name}',
            '   - phần MÔ TẢ CHI TIẾT nội dung ảnh bằng tiếng Việt.',
            f'3) Di chuyển file ảnh gốc vào folder "{attachments}" rồi nhúng vào .md bằng'
            ' ![[tên-ảnh]].')
    else:
        steps = (
            f'File VĂN BẢN vừa tải lên nằm ở: {staged}',
            'Hãy:',
            '1) Đọc toàn bộ nội dung.',
            f'2) Tạo file Markdown SẠCH tại folder "{sources}" tên "{slug}.md" gồm:',
            '   - frontmatter: type: source, source_kind phù hợp, status: unprocessed,'
            f' created (hôm nay), original: {name}',
            '   - nội dung đã định dạng gọn gàng, giữ nguyên thông tin, bỏ rác.',
            f'3) Xóa file gốc tại {staged}.')
    closing = 'CHỈ in ra đường dẫn đầy đủ của file .md đã tạo, không giải thích thêm.'
    return '\n'.join((*steps, closing))


# The engine is asked to print the note's path; a Windows or a POSIX one is accepted.
_PRINTED_MD_PATH = re.compile(r'[A-Za-z]:\\[^\n"]+\.md|/[^\n"]+\.md')


@api.post('/ingest-upload')
async def ingest_upload(
    staged: str = Form(...), sources: str = Form(...), attachments: str = Form(''),
    kind: str = Form('file'), name: str = Form(''),
):
    """Have the background engine turn a staged file into a source note: text is cleaned up, an image described."""
    engine = _deps().ingest_engine()  # the auxiliary model the owner chose for background work
    if not engine.is_available():
        return {'ok': False, 'error': localefmt.chu(
            'Engine việc nền chưa sẵn sàng (kiểm tra trang Model)',
            'The background engine is not ready (check the Models page)')}
    slug = _deps().sanitize_filename(os.path.splitext(name)[0]) or 'source'
    reply = ''
    prompt = _ingest_instructions(kind, staged, sources, attachments, slug, name)
    async for event in engine.query(prompt):
        if event['type'] == 'error':
            return {'ok': False, 'error': event['content'][:200]}
        if event['type'] == 'final':
            reply = event.get('content', '')
    found = _PRINTED_MD_PATH.search(reply)
    md_path = found.group(0).strip() if found else os.path.join(sources, f'{slug}.md')
    if not os.path.exists(md_path):
        failed = localefmt.chu('Không tạo được .md', 'Could not create the .md file')
        return {'ok': False, 'error': failed, 'raw': reply[:200]}
    return {'ok': True, 'md_path': md_path, 'md_name': os.path.basename(md_path),
            'folder': os.path.basename(sources)}


# ---- the standard brain layout ----

_PREFIX = r'^(\d+\s*[-_.]\s*)?'  # folders may carry a number in front, as in "06 - Sources"


def _folder_rule(key, detect, create, essential, label=None, alt=None) -> dict:
    """A layout entry for one folder. `detect` is matched against top-level names ignoring case;
    `create` is the name made when nothing matches; `alt` is an older place that still counts."""
    rule = {'key': key, 'label': label or key, 'kind': 'dir', 'detect': detect}
    if alt:
        rule['alt'] = alt
    rule['create'], rule['essential'] = create, essential
    return rule


def _journal(key: str, create: str) -> dict:
    # Bullet-journal notebooks read by dataview; "01 - Daily Log", "Daily Log" and "Daily" all match.
    return _folder_rule(key, _PREFIX + key + r'(\s*log)?$', create, False, label=f'{key} log')


# Checked whenever a vault is opened; the first four are the ones a brain cannot run without.
STANDARD_STRUCTURE = [
    _folder_rule('sources', _PREFIX + 'sources$', 'sources', True),  # what the owner brings in
    _folder_rule('agents', r'^agents$', 'agents', True, alt='Naota/agents'),
    _folder_rule('workflows', r'^workflows$', 'workflows', True, alt='Naota/workflows'),
    _folder_rule('memory', r'^memory$', 'memory', True, alt='Memory'),
    # skills/<slug>/SKILL.md, grouped by their `group` field and mirrored into .claude/skills
    # for native Claude (which is also where they used to live).
    _folder_rule('skills', r'^skills$', 'skills', False, alt='.claude/skills'),
    _folder_rule('wiki', _PREFIX + 'wiki$', 'wiki', False),  # distilled notes, feeds the graph
    _folder_rule('attachments', _PREFIX + 'attachments$', 'attachments', False),
    _folder_rule('dashboard', _PREFIX + 'dashboard$', '00 - Dashboard', False),
    _journal('daily', '01 - Daily Log'),
    _journal('weekly', '02 - Weekly Log'),
    _journal('monthly', '03 - Monthly Log'),
    _journal('future', '04 - Future Log'),
]


def _find_rule(root: Path, rule: dict, folders) -> tuple:
    """(present, where) of one layout rule inside `root`."""
    kind = rule['kind']
    if kind == 'exact':
        hit = (root / rule['path']).exists()
        return hit, (rule['path'] if hit else None)
    if kind == 'file_any':
        named = next((f for f in rule['files'] if (root / f).exists()), None)
        return named is not None, named
    if kind != 'dir':
        return False, None
    # Case is ignored, so on Linux "Memory" and "memory" can both match. The canonical spelling
    # wins, otherwise the Structure table could name the folder the app does not read.
    hits = sorted(d for d in folders if re.match(rule['detect'], d.strip(), re.IGNORECASE))
    if hits:
        return True, (rule['create'] if rule['create'] in hits else hits[0])
    old = rule.get('alt')
    if old and (root / old).exists():
        return True, old  # not migrated yet, still there
    return False, None


def _top_folders(root: Path) -> list:
    with suppress(Exception):
        return [d for d in os.listdir(root) if os.path.isdir(root / d)]
    return []


def structure_report(root: Path):
    """One row per STANDARD_STRUCTURE entry: key, label, present, where, essential."""
    folders = _top_folders(root)
    report = []
    for rule in STANDARD_STRUCTURE:
        present, where = _find_rule(root, rule, folders)
        report.append({'key': rule['key'], 'label': rule['label'], 'present': present,
                       'where': where, 'essential': rule['essential']})
    return report


# The three seeds below keep the `NAME = (` ... `)` shape: test_brain_seed_ngon_ngu reads them
# out of this source text and compares them with brain_seed_i18n.
NAOTA_README = (
    '# Naota\n\nLớp điều phối của NAOTA trong vault này.\n\n'
    '- `agents/` - các Agent (vai trò + skills + bộ nhớ riêng)\n'
    '- `workflows/` - quy trình nhiều agent (status active/off)\n'
    '- Skills dùng chung ở `skills/` (tự mirror sang `.claude/skills` cho Claude Code native)\n'
)
DASHBOARD_SEED = (
    '# Dashboard\n\n## 🔴 Nhiệm vụ quá hạn\n\n'
    '```tasks\nnot done\ndue before today\nsort by due\nlimit 20\n```\n\n## 🟡 Nhiệm vụ hôm nay\n\n'
    '```tasks\nnot done\ndue today\n```\n\n## 🟢 Sắp tới\n\n'
    '```tasks\nnot done\ndue after today\nsort by due\nlimit 20\n```\n\n## 📥 Chưa có hạn\n\n'
    '```tasks\nnot done\nno due date\nlimit 20\n```\n'
)
# Task Inbox is written only when "+ Task" needs it (files_taskadd). New brains no longer get
# an empty one: owners never opened it and it cluttered the Dashboard folder.
TASKINBOX_SEED = '# Task Inbox\n\nViệc thêm nhanh từ dashboard - kéo về đúng sổ khi rảnh.\n'
SCHEMA_SEED = ''.join((
    '# AGENTS.md - Vault Schema (Naota)\n\n',
    '> Vault này hoạt động với NAOTA. Cấu trúc:\n\n',
    '- `01 - Daily Log/` → `04 - Future Log/` - bộ sổ bullet journal (nhật ký ngày/tuần/tháng/tương'
    ' lai, chứa task `- [ ]`; khối dataview kéo việc từ đây)\n',
    '- `06 - Sources/` - ghi chú thô (source of truth)\n',
    '- `07 - Wiki/` - tri thức đã chưng cất, có `[[wikilink]]`\n',
    '- `memory/` - bộ nhớ dài hạn của Naota (facts + conversations)\n',
    '- `Naota/` - agents + workflows\n\n',
    'Nguyên lý: Sources → (ingest) → Wiki. Tri thức tích luỹ, không tái phát hiện.\n'))


def _write_dashboard_note(root: Path) -> None:
    # Made once, then the note is the owner's. Its ```tasks blocks run on Naota's dashboard.
    folder = _deps().resolve_subfolder(str(root), _PREFIX + 'dashboard$', '00 - Dashboard')
    note = Path(folder) / 'Dashboard.md'
    if not note.exists():
        note.write_text(brain_seed_i18n.chon(DASHBOARD_SEED), encoding='utf-8')


def _write_wiki_frame(root: Path) -> None:
    # Schema doc, wiki navigation and HANDOFF are seeded once and then left to the owner and the
    # AI. An existing wiki folder ("07 - Wiki") is reused rather than adding a second one.
    import meta_tools

    wiki = _deps().resolve_subfolder(str(root), _PREFIX + 'wiki$', 'wiki')
    meta_tools.ensure_brain_pattern(str(root), wiki)


def _create_missing(root: Path) -> None:
    present = {row['key'] for row in structure_report(root) if row['present']}
    for rule in (r for r in STANDARD_STRUCTURE if r['key'] not in present):
        with _logged(f"[brain scaffold] {rule['key']}: "):
            if rule['kind'] in ('dir', 'exact'):
                (root / rule['create']).mkdir(parents=True, exist_ok=True)
            elif rule['kind'] == 'file_any':
                (root / rule['create']).write_text(SCHEMA_SEED, encoding='utf-8')


def scaffold_brain(root):
    """Bring one brain up to the standard layout. Running it twice changes nothing.

    In turn: the missing layout folders, Naota/README.md, the dashboard note, the memory seed,
    then the system capabilities, the wiki frame and the operations index (Naota/index.md).
    Used for the default brain at start-up, for every new brain and by /vault/init."""
    folder = Path(root)
    folder.mkdir(parents=True, exist_ok=True)
    _create_missing(folder)
    readme = folder / 'Naota' / 'README.md'
    if not readme.exists():
        readme.parent.mkdir(parents=True, exist_ok=True)
        readme.write_text(brain_seed_i18n.chon(NAOTA_README), encoding='utf-8')
    with _logged('[brain scaffold] dashboard seed: '):
        _write_dashboard_note(folder)
    with suppress(Exception):
        _deps().brain_memory_dir(str(folder))  # makes memory/ and its MEMORY.md
    # Skills and loops that ship with the app are mirrored by manifest: added when missing,
    # refreshed by a release, left alone once the owner has edited them.
    with _logged('[system sync] '):
        system_sync.sync_brain(str(folder))
    with _logged('[meta tools seed] '):
        _write_wiki_frame(folder)
    with _logged('[naota index] '):
        _deps().rebuild_index(str(folder))


def scaffold_default_brain():
    """Start-up: the default brain is laid out before anyone opens it, so a fresh install shows no
    "structure is not standard" banner."""
    target = _deps().default_brain_dir()
    with _logged('[brain scaffold] '):
        scaffold_brain(target)


def _brain_folders():
    """Visible folders right under BRAINS_DIR, sorted by path."""
    parent = Path(_deps().brains_dir())
    if not parent.is_dir():
        return []
    return [d for d in sorted(parent.iterdir()) if d.is_dir() and not d.name.startswith('.')]


def sync_system_everywhere():
    """Start-up: refresh the shipped skills and loops in every brain under BRAINS_DIR.

    Any brain the owner picks then has the defaults, and older brains pick up what a new release
    adds (files the owner changed are kept). Only system files are touched, no folder is made.
    Brains outside BRAINS_DIR (path:) are synced by build_system_prompt when first used."""
    with _logged('[system sync all] '):
        for folder in _brain_folders():
            system_sync.ensure_synced(folder)


def reseed_language(code: str):
    """The owner has just chosen the interface language: seed files nobody edited yet are
    rewritten in it, in every brain (brain_seed_i18n.doi_ngon_ngu). The default brain is made
    at start-up, before the language is known, so this is its one chance to match."""
    with _logged('[brain seed lang] '):
        for folder in _brain_folders():
            brain_seed_i18n.doi_ngon_ngu(folder, code)


def _what_to_move(old: Path, target: Path):
    """The folder worth moving from an old location, or None.

    A hand-made 'Brain Default' inside the old folder is taken instead of the folder itself, so
    the result is not brains/Brain Default/Brain Default."""
    nested = old / 'Brain Default'
    picked = nested if nested.is_dir() and any(nested.iterdir()) else old
    if picked.resolve() == target.resolve():
        return None
    return picked if picked.is_dir() and any(picked.iterdir()) else None


def _merge_into(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for entry in source.iterdir():
        landing = target / entry.name
        if not landing.exists():  # what is already there wins
            shutil.move(str(entry), str(landing))
    print(f'[brain migrate] {source} -> {target}', file=sys.stderr)


def migrate_legacy_brain():
    """Start-up: an old single brain moves into <BRAINS_DIR>/Brain Default.

    Only while that folder is still empty, so nothing is overwritten and a rerun is harmless.
    Looked for, in order: BRAIN_PATH (/data/brain), <project>/Brain Default, <project>/brain."""
    with _logged('[brain migrate] '):
        target = _deps().default_brain_dir()
        if target.is_dir() and any(target.iterdir()):
            return
        project = _deps().project_root()
        for old in (Path(_deps().legacy_brain_path()), project / 'Brain Default', project / 'brain'):
            with _logged(f'[brain migrate] {old}: '):
                source = _what_to_move(old, target)
                if source is not None:
                    _merge_into(source, target)
                    return


@api.get('/vault/check')
def vault_check(brain: str = Query('brain')):
    """How the selected vault compares with the standard layout."""
    root = Path(_deps().brain_root(brain))
    rows = structure_report(root)
    lacking = [row for row in rows if not row['present']]
    lacking_core = len([row for row in lacking if row['essential']])
    return {'root': str(root), 'items': rows, 'ok': lacking_core == 0,
            'missing': len(lacking), 'missing_essential': lacking_core}


@api.post('/vault/init')
async def vault_init(brain: str = Form('brain')):
    """Create what the vault lacks to run with Naota.

    It uses the same scaffold as a new brain (layout, memory seed, schema and wiki navigation, system
    capabilities, index), so an outside vault opened through path: gets every default feature as well."""
    root = Path(_deps().brain_root(brain))
    created = [row['label'] for row in structure_report(root) if not row['present']]
    try:
        scaffold_brain(root)
    except Exception as exc:
        return JSONResponse({'ok': False, 'error': str(exc)}, status_code=500)
    return {'ok': True, 'created': created}


# Old nested folders and where the flat layout wants them.
_FLATTEN = {'Naota/agents': 'agents', 'Naota/workflows': 'workflows', 'Memory': 'memory'}


@api.post('/brain/migrate')
async def brain_migrate(brain: str = Form('brain')):
    """Bring a brain to the one flat layout: agents/ workflows/ memory/ skills/.

    Safe: a folder is moved only when the old one exists and the new one does not yet, so nothing is overwritten
    and running it again is harmless."""
    root = Path(_deps().brain_root(brain))
    report = {'ok': True, 'root': str(root), 'moved': [], 'skipped': []}
    for old, new in _FLATTEN.items():
        if (root / new).exists():
            report['skipped'].append(localefmt.chu(
                f'{new} (đã tồn tại - bỏ qua)', f'{new} (already exists - skipped)'))
        elif (root / old).is_dir():
            try:
                (root / new).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(root / old), str(root / new))
                report['moved'].append(f'{old} → {new}')
            except Exception as exc:
                report['skipped'].append(f'{old}: {exc}')
    return report


def clean_brain_name(name: str) -> str:
    """A folder name for a brain: no path separators or characters Windows rejects, 60 at most."""
    trimmed = (name or '').strip().strip('.')
    return re.sub(r'[\\/:*?"<>|]+', '', trimmed)[:60].strip()


# ---- the brain list ----

# GET /brains used to recount every brain's .md files on each call (302 ms, p95 519 ms on a real
# 5,420-note vault), and the dashboard asks twice while opening. So each existing brain's count
# is kept for a minute: a fresh note may show up to a minute late, a new brain is counted at once,
# and a count that failed is not kept.
NOTE_COUNT_TTL_S = 60.0
note_counts: dict = {}  # (brain folder, cap) -> (count, time.monotonic() at counting)
_counting = Lock()  # the dashboard's two start-up reads count each brain once


def _remembered_count(key):
    hit = note_counts.get(key)
    fresh = hit is not None and 0 <= time.monotonic() - hit[1] < NOTE_COUNT_TTL_S
    return hit[0] if fresh else None


def _note_count(path: str, cap: int) -> int:
    """count_md(path, cap) served from memory while fresh. Errors of the count reach the caller."""
    known = _remembered_count((path, cap))
    if known is not None:
        return known
    with _counting:
        known = _remembered_count((path, cap))  # whoever held the lock may have counted it already
        if known is None:
            began = time.monotonic()
            known = _deps().count_md(path, cap)
            note_counts[(path, cap)] = (known, began)
        return known


def _picker_row(folder: Path, default_resolved) -> dict:
    notes = 0
    with suppress(Exception):
        notes = _note_count(str(folder), _deps().note_cap())
    # `name` is the folder, the brain's address everywhere; `label` is the shown name, which a
    # rename changes without moving anything.
    return {'name': folder.name, 'label': brain_label.display(folder), 'path': str(folder),
            'notes': notes, 'notes_capped': notes >= _deps().note_cap(),
            'is_default': _resolved(folder) == default_resolved}


def _forget_counts_except(alive: set) -> None:
    for key in [k for k in list(note_counts) if k[0] not in alive]:
        note_counts.pop(key, None)


def brain_listing() -> dict:
    """Everything GET /brains returns; disk work, so callers run it in a worker thread.

    Counting goes through count_md (scandir with a hard cap, no symlinks followed). The old
    rglob("*.md") walked whole trees with no limit, 136 ms for 4 brains and 837 notes and growing,
    at every dashboard boot. A brain that reaches the cap says so with notes_capped."""
    parent = Path(_deps().brains_dir())
    with suppress(Exception):
        parent.mkdir(parents=True, exist_ok=True)
    default = _deps().default_brain_dir()
    default_resolved = _resolved(default, fallback=default)
    try:
        folders = sorted(parent.iterdir(), key=lambda entry: entry.name.lower())
        rows = [_picker_row(f, default_resolved) for f in folders
                if f.is_dir() and not f.name.startswith('.')]
    except Exception as exc:
        return {'dir': str(parent), 'brains': [], 'error': str(exc)}
    _forget_counts_except({row['path'] for row in rows})  # the cache never outgrows the list
    picked = []
    with suppress(Exception):
        picked = _settings().get(brain_order.SETTINGS_KEY) or []
    # The owner's own order first, then the rest by shown name.
    return {'dir': str(parent), 'brains': brain_order.sort(rows, picked)}


@api.get('/brains')
async def list_brains():
    """Every brain in BRAINS_DIR (one per subfolder) with its .md note count. The brain picker is filled from here,
    on the server, rather than from localStorage."""
    return await asyncio.to_thread(brain_listing)


# ---- saved orders ----

_NOT_JSON = object()


def _json_field(field: str):
    """The JSON value of a form field ('' reads as []), or _NOT_JSON."""
    with suppress(json.JSONDecodeError):
        return json.loads(field or '[]')
    return _NOT_JSON


def _json_list(field: str):
    """The list a form field holds as JSON; None when it holds something else."""
    value = _json_field(field)
    return value if isinstance(value, list) else None


def _order_refused() -> JSONResponse:
    message = localefmt.chu('Thứ tự không hợp lệ', 'Invalid order')
    return JSONResponse({'ok': False, 'error': message}, status_code=400)


async def _save_settings(changes: dict) -> None:
    await asyncio.to_thread(config.update_settings, changes)


@api.post('/brains/order')
async def brain_set_order(order: str = Form('[]')):
    """Store the brain list order from the picker's Reorder mode.

    `order` is a JSON list of brain FOLDER names, top first. It is kept in settings.json so every device shows the
    same order; brains not in it follow the ordered ones, by display label."""
    wanted = _json_field(order)  # any JSON value; brain_order.clean sorts it out
    if wanted is _NOT_JSON:
        return _order_refused()
    folders = brain_order.clean(wanted)
    await _save_settings({brain_order.SETTINGS_KEY: folders})
    return {'ok': True, 'order': folders}


def _ui_order():
    import ui_order  # loaded on first use, not at server start

    return ui_order


def _pet_menu():
    import pet_menu  # loaded on first use, not at server start

    return pet_menu


@api.get('/ui/order')
def ui_order_get():
    """The owner's order of each page's tag list (ui_order.py), as one list of tag keys per page."""
    return {'ok': True, 'orders': _ui_order().read(_settings())}


@api.post('/ui/order')
async def ui_order_set(scope: str = Form(...), order: str = Form('[]')):
    """Store the order of one tag list (`scope` is tags_agents or tags_teams), top first."""
    tags = _ui_order()
    wanted = _json_list(order)
    if wanted is None or scope not in tags.SCOPES:
        return _order_refused()
    merged = tags.updated(_settings(), scope, wanted)
    await _save_settings({tags.SETTINGS_KEY: merged})
    return {'ok': True, 'order': merged[scope]}


@api.get('/pet/menu')
def pet_menu_get():
    """The mascot menu as the owner arranged it (pet_menu.py): {state, rev, items}; the default six until changed."""
    return {'ok': True, 'menu': _pet_menu().read(_settings())}


def _store_pet_menu(items, base_rev, hidden=None):
    """Check and write while holding the settings lock: two windows saving at once cannot both
    pass the revision check. Gives (refusal code, or '', and the menu as now stored)."""
    mascot = _pet_menu()
    with config._SETTINGS_LOCK:
        current = config.read_settings()
        code, menu = mascot.check_save(current, items, base_rev, hidden)
        if not code:
            current[mascot.SETTINGS_KEY] = menu
            config.write_settings(current)
        return code, mascot.read(current)


_PET_MENU_WORDING = {
    'conflict': ('Menu linh vật vừa được đổi ở cửa sổ khác. Tải lại để xem bản mới.',
                 'The mascot menu was just changed in another window. Reload to see it.'),
    'invalid_saved': ('Cấu hình menu đã lưu bị lỗi nên chưa lưu đè được.',
                      'The saved menu settings are damaged, so they cannot be saved over yet.'),
}


@api.post('/pet/menu')
async def pet_menu_set(items: str = Form('[]'), base_rev: int = Form(-1), hidden: str = Form('[]')):
    """Store the mascot menu. `items` is a JSON list of action ids, top first; `hidden` comes only from older
    dashboards and is left out; `base_rev` is the revision the menu was edited from.

    Any addition, reordering or removal is accepted, down to an empty menu. A stale revision answers 409 so one
    window never overwrites a newer menu saved by another."""
    # Anything that is not a JSON list goes on as 'bad', which pet_menu.check_save refuses.
    listed, hidden_ids = _json_list(items), _json_list(hidden)
    code, menu = await asyncio.to_thread(
        _store_pet_menu, 'bad' if listed is None else listed, base_rev,
        'bad' if hidden_ids is None else hidden_ids)
    if not code:
        return {'ok': True, 'menu': menu}
    known = _PET_MENU_WORDING.get(code)
    text = localefmt.chu(*(known or ('Danh sách chức năng không hợp lệ.', 'Invalid list of features.')))
    body = {'ok': False, 'code': code, 'error': text, 'menu': menu}
    return JSONResponse(body, status_code=409 if known else 400)


def _first_ids(wanted: list) -> list:
    return [str(item) for item in wanted][:500]


@api.post('/projects/order')
async def projects_set_order(brain: str = Form(...), order: str = Form('[]')):
    """The owner's order of one brain's projects (a JSON list of project ids, top first)."""
    wanted = _json_list(order)
    if wanted is None:
        return _order_refused()
    save = _deps().store().set_project_order
    return {'ok': True, 'ordered': await asyncio.to_thread(save, brain, _first_ids(wanted))}


@api.post('/sessions/pin-order')
async def sessions_set_pin_order(order: str = Form('[]')):
    """The owner's order of pinned chats (a JSON list of session ids, top first)."""
    wanted = _json_list(order)
    if wanted is None:
        return _order_refused()
    save = _deps().store().set_pin_order
    return {'ok': True, 'ordered': await asyncio.to_thread(save, _first_ids(wanted))}


# ---- create, rename, delete, default ----


@api.post('/brains/new')
async def new_brain(name: str = Form(...)):
    """Create a brain: a new folder in BRAINS_DIR with the standard layout."""
    folder = clean_brain_name(name)
    if not folder:
        return _refuse('Tên brain không hợp lệ', 'Invalid brain name', 400)
    target = Path(_deps().brains_dir()) / folder
    if target.exists():
        return _refuse('Brain đã tồn tại', 'Brain already exists', 400)
    try:
        scaffold_brain(target)
    except Exception as exc:
        return JSONResponse({'ok': False, 'error': str(exc)}, status_code=500)
    finally:
        _brain_paths_changed()
    # Rebuilding a deleted brain's name clears its tombstone, or the next sync deletes it again.
    git_brain.clear_tombstone(_deps().brains_dir(), folder)
    return {'ok': True, 'name': folder, 'path': str(target)}


def _label_target(brain: str) -> Path:
    asked = (brain or '').strip()
    if asked in ('', 'brain'):
        return _deps().default_brain_dir()
    if asked.startswith('path:'):
        return Path(asked[5:])
    return Path(_deps().brains_dir()) / clean_brain_name(asked)


def _outside(target: Path, managed: Path) -> bool:
    """True unless `target` lies strictly inside the managed BRAINS_DIR."""
    return target == managed or managed not in target.parents


@api.post('/brains/label')
async def brain_set_label(brain: str = Form(...), label: str = Form('')):
    """Rename how a brain is SHOWN; its folder stays put.

    Everything addressed by the folder (saved choices, bots, reminders, loops, Kanban jobs, chats, git backup,
    `/brains/<folder>/...` links in notes and chats) therefore keeps working. The default brain can be renamed too.
    `brain` is "brain", "path:<folder>" or a folder name in BRAINS_DIR. An empty `label`, or one equal to the
    folder name, drops the custom name."""
    target = _resolved(_label_target(brain))
    managed = _resolved(Path(_deps().brains_dir())) if target is not None else None
    if managed is None:
        return _refuse('Brain không tồn tại', 'Brain does not exist', 404)
    if _outside(target, managed) or not target.is_dir():
        return _refuse('Brain không tồn tại hoặc nằm ngoài phạm vi quản lý',
                       'Brain does not exist or is outside the managed area', 404)
    wanted = brain_label.clean(label)
    owner = brain_label.taken_by(managed, wanted, except_root=target) if wanted else None
    if owner:
        return _refuse(f'Đã có brain tên "{wanted}" (thư mục {owner})',
                       f'A brain named "{wanted}" already exists (folder {owner})', 409)
    try:
        shown = await asyncio.to_thread(brain_label.write, target, wanted)
    except OSError as exc:
        return JSONResponse({'ok': False, 'error': str(exc)}, status_code=500)
    return {'ok': True, 'folder': target.name, 'label': shown, 'path': str(target)}


_SYNC_TASKS = set()  # keeps the post-change backups referenced until they finish


def _move_to_trash(root: Path, trash_dir: str, folder: str):
    """Trash the brain and write the tombstone that carries the deletion to synced machines.

    All or nothing: if the tombstone fails the brain is put back, because a brain gone without a
    tombstone comes back at the next sync (_restore_missing_brains)."""
    trashed = git_brain.move_to_trash(str(root), trash_dir, folder)  # retries on Windows
    try:
        git_brain.write_tombstone(_deps().brains_dir(), folder)
    except Exception:
        if trashed:
            shutil.move(trashed, str(root))
        raise
    return trashed


def _sync_soon() -> None:
    """Push a brain-level change (a deletion, a new default) to GitHub now instead of at the next
    6-hour round, so other machines learn of it before they can undo it. Best effort."""
    with suppress(Exception):
        plan = config.read_settings().get('backup', {}) or {}
        if plan.get('enabled') and backup_github.ready(plan) and git_brain.has_git():
            job = asyncio.create_task(asyncio.to_thread(_deps().run_backup))
            _SYNC_TASKS.add(job)
            job.add_done_callback(_SYNC_TASKS.discard)


@api.post('/brains/delete')
async def delete_brain(name: str = Form(...), confirm: str = Form('')):
    """Delete a brain by moving it to the local trash (kept 30 days) with a tombstone for synced machines.

    `confirm` must repeat the name. The default brain cannot be deleted, and nothing outside BRAINS_DIR."""
    folder = clean_brain_name(name)
    if not folder:
        return _refuse('Tên brain không hợp lệ', 'Invalid brain name', 400)
    if (confirm or '').strip() != folder:
        return _refuse('Xác nhận không khớp tên brain', 'The confirmation does not match the brain name', 400)
    home = Path(_deps().brains_dir())
    target = (home / folder).resolve()
    if _outside(target, home.resolve()):
        return _refuse('Brain ngoài phạm vi quản lý', 'Brain is outside the managed area', 400)
    if target == _deps().default_brain_dir().resolve():
        return _refuse('Không thể xoá Brain mặc định. Đặt brain khác làm mặc định trước.',
                       'The default Brain cannot be deleted. Make another brain the default first.', 400)
    if not target.is_dir():
        return _refuse('Brain không tồn tại', 'Brain does not exist', 404)
    trash_dir = str(config.STATE_DIR / 'brain-trash')
    try:
        trashed = await asyncio.to_thread(_move_to_trash, target, trash_dir, folder)
    except Exception as exc:
        return _refuse(f'Không xoá được (brain đang bận?): {exc}',
                       f'Could not delete (is the brain busy?): {exc}', 500)
    finally:
        _brain_paths_changed()
    _sync_soon()  # rather than waiting up to 6 hours
    return {'ok': True, 'name': folder, 'trashed': bool(trashed)}


def _top_level_brain(brain: str):
    """The managed brain folder `brain` names, but only one sitting directly in BRAINS_DIR (the
    only kind that can be deleted by name or become the default); None otherwise."""
    found = _deps().managed_brain_dir(brain)
    home = None if found is None else _resolved(Path(_deps().brains_dir()))
    return found if home is not None and found.parent == home else None


@api.post('/brains/default')
async def brain_set_default(brain: str = Form(...)):
    """Make another brain the default, which lets the old default be deleted.

    The choice is a file at the top of BRAINS_DIR (server/default_brain.py), so it travels with the GitHub backup
    and every synced machine agrees. What moves to the new default: everything naming the default brain by the short
    name "brain" (the picker's "default" entry, records saved that way, a chat turn whose brain folder is gone). What
    stays with its folder: the brain's files, loops and reminders, and anything saved with the folder's path. The
    old default becomes an ordinary brain that can be deleted like any other."""
    chosen = _top_level_brain(brain)
    if chosen is None:
        return _refuse('Brain không tồn tại hoặc nằm ngoài phạm vi quản lý',
                       'Brain does not exist or is outside the managed area', 404)
    before = None
    with suppress(OSError):
        before = _deps().default_brain_dir().resolve()
    if before is not None and chosen == before:
        return {'ok': True, 'name': chosen.name, 'label': brain_label.display(chosen), 'unchanged': True}
    done, why = await asyncio.to_thread(default_brain.set_folder, _deps().brains_dir(), chosen.name)
    _brain_paths_changed()
    if not done:
        return _refuse('Không đặt được brain này làm mặc định', 'Could not make this brain the default',
                       400 if why == 'invalid' else 404)
    # The scheduler finds the default brain by itself but others only once registered, so the
    # old default is registered to keep its loops running.
    if before is not None and before.is_dir():
        with suppress(Exception):
            _deps().loops().register_brain(str(before))
    _sync_soon()
    return {'ok': True, 'name': chosen.name, 'label': brain_label.display(chosen),
            'previous': '' if before is None else before.name}


def _size_or_zero(read, path: str) -> int:
    with suppress(Exception):
        return len(read(path))
    return 0


def _bots_of(path: str) -> list:
    """Bots that answer from the brain at `path`, directly or through one of its agents."""
    tied = []
    with suppress(Exception):
        for bot in chatbot_store.list_bots():
            direct = brain_ident.same_brain(bot.get('brain'), path)
            via_agent = brain_ident.same_brain((bot.get('agent') or {}).get('brain'), path)
            if direct or via_agent:
                tied.append({'id': bot.get('id') or '', 'name': bot.get('name') or bot.get('id') or ''})
    return tied


def _ties_of(root: Path) -> dict:
    """What deleting `root` would stop: its loops and pending reminders go to the trash with it,
    and bots tied to it lose their brain."""
    path = str(root)
    bots = _bots_of(path)
    return {'loops': _size_or_zero(_deps().loops().list_loops, path),
            'reminders': _size_or_zero(_deps().reminders().live_views, path), 'bots': bots}


@api.get('/brains/ties')
async def brain_ties(brain: str = Query(...)):
    """Asked by the delete form first, so it can list what the deletion would stop."""
    chosen = _top_level_brain(brain)
    if chosen is None:
        return _refuse('Brain không tồn tại', 'Brain does not exist', 404)
    return {'ok': True, **(await asyncio.to_thread(_ties_of, chosen))}


def register(app, deps: BrainsDeps) -> APIRouter:
    """Attach the routes, called at the very spot of the old route block in main.py."""
    _wired['deps'] = deps
    app.include_router(api)
    return api
