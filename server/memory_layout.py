"""Where a Naota brain keeps its long-term memory, and the safe way to write the files there.

Memory lives INSIDE the chosen brain, so it moves with the brain. The folder is `memory/`; a
capitalised `Memory/` is the old layout and is only read when it is the only one. Every memory read
and write asks main's `_brain_memory_dir`, which also creates the skeleton and heals a stray `Memory/`.

main.py keeps `_brain_memory_dir` and `_thu_muc_bo_nho` (the qualified trial checks them there) and
calls the repair and the skeleton from here. The index ceiling stays in main.py (tests change it
there), so it arrives through `MemoryLayoutDeps`."""
import contextlib
import os
import re
import shutil
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import brain_seed_i18n         # seed text in the owner's language
import main_prompt_rendering   # the pure formatter of the memory index
# Index readers that predate the shared formatter use its line matcher.
from main_prompt_rendering import _MEM_ITEM_RE  # noqa: F401


class MemoryLayoutDeps(NamedTuple):
    memory_index_max: Callable[[], int]     # main.MEMORY_INDEX_MAX, read on every call


_deps: MemoryLayoutDeps | None = None


def configure(deps: MemoryLayoutDeps) -> None:
    global _deps
    _deps = deps


# The index a new brain starts with (Vietnamese; brain_seed_i18n.chon picks the owner's language).
MEMORY_SEED = (
    "# Bộ nhớ Naota - Index\n\n"
    "> Chỉ mục bộ nhớ dài hạn của Naota. Mỗi dòng = 1 ký ức, trỏ tới file trong `facts/`.\n"
    "> Nội dung file này được nạp vào đầu mỗi câu hỏi để Naota nhớ ngữ cảnh.\n\n"
    "_(Chưa có ký ức nào. Naota sẽ học dần sau mỗi hội thoại.)_\n"
)
_INDEX_NAME = "MEMORY.md"
_SKELETON = ("facts", "conversations")

# A link into the old capitalised folder, rewritten when its index line is moved.
_CAPITAL_LINK = re.compile(r"(?<![\w/])Memory/")


@contextlib.contextmanager
def logged_errors(prefix: str):
    """Report any error inside the block on stderr under `prefix` and carry on."""
    try:
        yield
    except Exception as exc:  # noqa: BLE001 - memory upkeep never fails the caller
        print(f"{prefix} {exc}", file=sys.stderr)


def atomic_write_text(path, content: str, encoding: str = "utf-8"):
    """Write `content` to `path` so a reader sees the old file or the whole new one, never half.

    A plain write_text() cut short by a crash or a power cut leaves a truncated loop_config.json,
    automations.json or memory note behind, with broken JSON or frontmatter. Here the text goes to
    a sibling .tmp first, is flushed and fsynced, and then os.replace swaps it in."""
    target = Path(path)
    os.makedirs(target.parent, exist_ok=True)
    pending = target.with_suffix(f"{target.suffix}.tmp")
    swapped = False
    try:
        with open(pending, "w", encoding=encoding, newline="") as handle:
            handle.write(content)
            handle.flush()
            with contextlib.suppress(OSError):
                os.fsync(handle.fileno())
        os.replace(pending, target)
        swapped = True
    finally:
        if not swapped:   # leave no half-written .tmp behind; the error itself goes on up
            with contextlib.suppress(Exception):
                pending.unlink(missing_ok=True)


def _merge_index(stray: Path, target: Path) -> None:
    """Add the lines of a stray MEMORY.md to the standard one, leaving out lines it already has.

    MEMORY.md is the LIST of memories, not a memory. Kept as a renamed copy it would become a
    second index, and only one of the two reaches the prompt. Moved lines get their `Memory/`
    links pointed at `memory/`, where the files now are."""
    have = target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
    seen = {line.strip() for line in have.splitlines()}
    added = []
    for raw in stray.read_text(encoding="utf-8", errors="replace").splitlines():
        line = _CAPITAL_LINK.sub("memory/", raw).rstrip()
        if line.strip() and line.strip() not in seen:
            added.append(line)
    if added:
        os.makedirs(target.parent, exist_ok=True)
        lead = "\n" if have and not have.endswith("\n") else ""
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(lead + "\n".join(added) + "\n")


def _free_name_beside(taken: Path) -> Path:
    """A name next to `taken` that is not used yet, so an incoming copy is guaranteed never to overwrite."""
    for n in range(1, 100):
        label = " (từ Memory hoa)" if n == 1 else f" (từ Memory hoa {n})"
        option = taken.with_name(taken.stem + label + taken.suffix)
        if not option.exists():
            return option
    return taken.with_name(f"{taken.stem} (từ Memory hoa {int(time.time())}){taken.suffix}")


def _move_one(item: Path, rel: Path, mem: Path, on_clash: Callable[[], None]) -> None:
    """Move one file of the stray folder into `mem`; `on_clash` hears when both copies stay."""
    dest = mem / rel
    if rel.name == _INDEX_NAME:
        _merge_index(item, dest)
        item.unlink()
        return
    if dest.exists() and dest.read_bytes() == item.read_bytes():
        item.unlink()            # the very same bytes: drop the duplicate instead of keeping clutter
        return
    os.makedirs(dest.parent, exist_ok=True)
    if dest.exists():
        dest = _free_name_beside(dest)
        on_clash()
    shutil.move(str(item), str(dest))


def _same_folder(one: Path, other: Path) -> bool:
    """Whether two paths name one folder (True when that cannot be told, to leave things alone)."""
    try:
        return one.samefile(other)
    except OSError:
        return True


def heal_capital_memory(root: Path, mem: Path) -> None:
    """Fold a stray `<root>/Memory` into the standard memory folder without overwriting anything.

    Linux treats `Memory/` and `memory/` as two folders (a Mac does not, which is why tests there
    never caught it). The CLAUDE.md and AGENTS.md Naota seeded used to say `Memory/` while every
    reader used `memory/`, so models wrote where nobody read: those memories were missing from the
    per-turn index and from memory_index, and `/brain/migrate` refused to merge because "memory
    already exists".

    The docs are fixed (CLAUDE.md, SCHEMA_SEED); this repairs brains that were already hit. It
    runs from main's `_brain_memory_dir`, the door every memory read and write goes through, so a brain
    heals on its next turn. On a clash BOTH copies stay: a spare file is easy to tidy, a lost
    memory is gone for good."""
    stray = root / "Memory"
    # An old brain with only the capitalised folder is a valid layout, and on a case-insensitive
    # disk (macOS, Windows) the two names are one folder.
    if mem.name == "Memory" or not stray.is_dir() or _same_folder(stray, mem):
        return
    moved, doubled, errors = [], [], []
    for item in sorted(p for p in stray.rglob("*") if p.is_file()):
        rel = item.relative_to(stray)
        name = str(rel).replace("\\", "/")
        try:
            _move_one(item, rel, mem, lambda: doubled.append(name))
            moved.append(name)
        except Exception as exc:  # noqa: BLE001 - one stuck file must not stop the others
            errors.append(f"{rel}: {exc}")
    # Empty sub-folders go deepest first, then the stray folder itself.
    folders = sorted((p for p in stray.rglob("*") if p.is_dir()), key=lambda p: len(p.parts),
                     reverse=True)
    for folder in [*folders, stray]:
        with contextlib.suppress(OSError):
            folder.rmdir()
    if stray.exists():
        errors.append("Memory/ còn file lạ nên giữ nguyên thư mục")
    if moved or errors:
        note = f"[memory hoa-thường] {root}: gộp {len(moved)} file từ Memory/ vào {mem.name}/"
        note += f"; giữ cả hai bản do trùng tên: {doubled}" if doubled else ""
        note += f"; lỗi: {errors}" if errors else ""
        print(note, file=sys.stderr)


def make_skeleton(mem: Path) -> None:
    """The sub-folders of a memory folder, and the seed index when it has none yet."""
    for sub in _SKELETON:
        (mem / sub).mkdir(parents=True, exist_ok=True)
    index = mem / _INDEX_NAME
    if not index.exists():
        index.write_text(brain_seed_i18n.chon(MEMORY_SEED), encoding="utf-8")


def fit_memory_index(mem: str, cap: int = None) -> str:
    """The memory index cut to its ceiling (main_prompt_rendering does the cutting)."""
    return main_prompt_rendering.fit_memory_index(mem, cap or _deps.memory_index_max())
