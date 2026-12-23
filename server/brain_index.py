"""Capability index of a brain: writes and keeps fresh `<brain>/Naota/index.md`.

The file lists every agent, skill, workflow, loop and plugin of one brain so that any
AI engine can see what exists before it creates more. This unit owns that one file and
writes nothing else. Everything it needs comes from the caller (see cach-noi.md).
"""
from __future__ import annotations

import os
import stat
import threading
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

Pick = Callable[[str, str], str]   # pick(vi, en) -> the sentence to print

KINDS = ("agents", "skills", "workflows", "loops", "plugins")
# Customer skills and other units cut the file on these exact headings, in this order.
HEADINGS = {"agents": "## Agents", "skills": "## Skills", "workflows": "## Workflows",
            "loops": "## Loops", "plugins": "## Plugins"}
# What the owner calls each kind, as (vi, en).
KIND_WORDS = {"agents": ("cộng sự", "agents"), "skills": ("kỹ năng", "skills"),
              "workflows": ("quy trình", "workflows"), "loops": ("việc lặp", "loops"),
              "plugins": ("plugin", "plugins")}
GATE_ENV = "NAOTA_ENABLE_USER_PLUGINS"   # name set on customer servers, printed verbatim
DEFAULT_BRAIN = "brain"

BRAINS_PER_SWEEP = 5              # floor is 4; 5 leaves two spare sweeps for 40 brains
PERIODIC_REBUILD_S = 25 * 60      # 30 min promise minus one cadence and one full wave
REASON_MAX = 320                  # longest realistic one-line OS error, measured 310

SKILL_ROOTS = ("skills", ".claude/skills", ".agents")
DISABLED_DIR = ".disabled"
PLUGIN_FILES = ("plugin.yaml", "plugin.yml", "plugin.py", "__init__.py")
# The wiki check may only read: these never reach Claude Code even if the caller lists them.
NOT_READ_ONLY = frozenset({"Bash", "WebFetch", "WebSearch", "Task", "Agent", "Write", "Edit",
                           "MultiEdit", "NotebookEdit"})

LINT_PROMPT = """You are checking the wiki of the knowledge base in the current folder for its owner.
You may only read. Never create, change, move or delete anything, and do not offer to.

Look for two kinds of trouble.

A. Things that make the owner doubt the wiki:
- pages or passages that contradict each other (name both places);
- statements that look out of date next to newer notes.

B. Things that make the wiki hard to find your way in:
- links that point to a page that does not exist;
- pages nothing links to;
- pages that cover the same subject twice;
- subjects many pages mention but no page explains.

Report as a short list the owner can skim and pick from, grouped under A and B.
One line per item: where it is, what is wrong, the smallest fix. Most important first.
Leave out a group that has nothing. If you find nothing worth the owner's time, say
plainly that the wiki is in good shape and stop. No introduction, no closing remarks."""


class ClaudeCodeMissing(Exception):
    """The caller's read-only launcher may raise this when Claude Code is not installed."""


@dataclass(frozen=True)
class Outcome:
    """Result of one rebuild: 'written', 'unchanged' or 'failed' (with a short reason)."""
    status: str
    reason: str = ""
    text: str = ""

    @property
    def ok(self) -> bool:
        return self.status != "failed"

    @property
    def written(self) -> bool:
        return self.status == "written"


# ---------------------------------------------------------------- text of the index

def _one(value: Any) -> str:
    """One line, every word kept: a description must not be able to fake a heading."""
    return "" if value is None else " ".join(str(value).split())


def _short(text: Any) -> str:
    line = _one(text)
    return line if len(line) <= REASON_MAX else line[:REASON_MAX - 3] + "..."


def _record(item: Any) -> Mapping:
    if isinstance(item, Mapping):
        return item
    return vars(item) if hasattr(item, "__dict__") else {"name": item}


def _names(value: Any) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    out = []
    for item in value or ():
        if isinstance(item, Mapping):
            item = item.get("name") or item.get("slug")
        if _one(item):
            out.append(_one(item))
    return out


def _slug(item: Mapping) -> str:
    return _one(item.get("slug"))


def _head(item: Mapping) -> str:
    return f"- **{_one(item.get('name')) or _slug(item)}** (`{_slug(item)}`)"


def _skill_on(skill: Mapping) -> bool:
    return skill.get("enabled") is None or bool(skill.get("enabled"))


def _workflow_on(workflow: Mapping) -> bool:
    return workflow.get("status") == "active"


def _on_off(on: Any, pick: Pick) -> str:
    return pick("đang bật", "on") if on else pick("đang tắt", "off")


def _loop_state(loop: Mapping, pick: Pick) -> str:
    if loop.get("paused"):   # a paused loop is reported as paused whatever `enabled` says
        return pick("tự tạm dừng vì lỗi", "auto-paused after errors")
    return _on_off(loop.get("enabled"), pick)


def _plugin_state(plugin: Mapping) -> str:
    if plugin.get("loaded"):
        return "running"
    if plugin.get("gated"):
        return "blocked"
    return "error" if plugin.get("error") else "off"


def _described(item: Mapping, pick: Pick) -> str:
    return _one(item.get("description")) or pick("(chưa có mô tả)", "(no description)")


def _agent_line(agent: Mapping, pick: Pick) -> str:
    parts = [f"{_head(agent)}: {_one(agent.get('role')) or pick('(chưa ghi vai)', '(no role given)')}"]
    for label, text in ((pick("mô hình AI", "model"), _one(agent.get("model"))),
                        (pick("kỹ năng", "skills"), ", ".join(_names(agent.get("skills")))),
                        ("tags", ", ".join(_names(agent.get("tags"))))):   # contract label
        if text:
            parts.append(f"{label}: {text}")
    return " | ".join(parts)


def _skill_line(skill: Mapping, pick: Pick) -> str:
    flag = "" if _skill_on(skill) else f" [{pick('ĐANG TẮT', 'DISABLED')}]"
    return f"{_head(skill)}{flag}: {_described(skill, pick)}"


def _workflow_line(workflow: Mapping, pick: Pick) -> str:
    who = _names(workflow.get("agents"))   # steps with nobody assigned drop out here
    steps = workflow.get("n_steps")
    line = f"{_head(workflow)} [{_on_off(_workflow_on(workflow), pick)}]: "
    line += f"{pick('số bước', 'steps')}: {len(who) if steps is None else steps}"
    if who:
        line += f" ({' > '.join(who)})"
    return f"{line}. {_described(workflow, pick)}"


def _loop_line(loop: Mapping, pick: Pick) -> str:
    every = _one(loop.get("interval_min"))
    every = (pick(f"{every} phút chạy một lần", f"every {every} min") if every
             else pick("chưa đặt bao lâu chạy một lần", "interval not set"))
    mode = _one(loop.get("mode")) or pick("chưa đặt", "not set")
    goal = _one(loop.get("goal")) or pick("(chưa ghi)", "(none given)")
    return (f"{_head(loop)} [{_loop_state(loop, pick)}]: {pick('mức quyền', 'mode')} {mode}, "
            f"{every}. {pick('Mục tiêu', 'Goal')}: {goal}")


def _plugin_line(plugin: Mapping, pick: Pick) -> str:
    state = _plugin_state(plugin)
    label = {"running": pick("đang chạy", "running"), "off": pick("đang tắt", "off"),
             "error": pick("bị lỗi", "error"),
             "blocked": pick(f"bị chặn bởi cài đặt máy chủ {GATE_ENV}",
                             f"blocked by server setting {GATE_ENV}")}[state]
    source = _one(plugin.get("source")) or pick("chưa rõ", "unknown")
    line = f"{_head(plugin)} [{label}] {pick('của', 'from')} {source}: {_described(plugin, pick)}"
    if state == "error":
        line += f" | {pick('lỗi', 'error')}: {_one(plugin.get('error'))}"
    # Printed as given: the caller already hid what the AI cannot call.
    for key, label in (("tools", pick("công cụ", "tools")), ("hooks", pick("móc vào", "hooks"))):
        if _names(plugin.get(key)):
            line += f" | {label}: {', '.join(_names(plugin.get(key)))}"
    return line


def _letters(name: str) -> tuple[str, str]:
    """Sort key by base letters, so Vietnamese marks do not push a group to the end."""
    plain = unicodedata.normalize("NFD", name.casefold().replace("đ", "d"))
    return "".join(ch for ch in plain if not unicodedata.combining(ch)), name


def _grouped(items: list, default_group: str, line: Callable, always: bool,
             pick: Pick) -> list[str]:
    groups: dict[str, list] = {}
    for item in items:
        groups.setdefault(_one(item.get("group")) or default_group, []).append(item)
    out: list[str] = []
    for name in sorted(groups, key=_letters):
        if always or len(groups) > 1:
            out += ["", f"### {name}", ""]
        out += [line(item, pick) for item in groups[name]]
    return out[1:] if out and not out[0] else out


def _section(kind: str, items: list, default_group: str, pick: Pick) -> list[str]:
    if kind == "agents":   # never grouped: an agent with two tags would show twice
        return [_agent_line(a, pick) for a in items]
    if kind == "skills":
        return _grouped(items, default_group, _skill_line, True, pick)
    if kind == "workflows":
        return _grouped(items, default_group, _workflow_line, False, pick)
    return [(_loop_line if kind == "loops" else _plugin_line)(x, pick) for x in items]


_ON_COUNT = {"skills": ("đang bật", "enabled", _skill_on),
             "workflows": ("đang bật", "active", _workflow_on),
             "loops": ("đang bật", "enabled", lambda x: bool(x.get("enabled"))),
             "plugins": ("đang chạy", "running", lambda x: bool(x.get("loaded")))}


def _overview(parts: dict, unread: set, pick: Pick) -> str:
    bits = []
    for kind in KINDS:
        word = pick(*KIND_WORDS[kind])
        if kind in unread:
            bits.append(pick(f"không đọc được {word}", f"{word} unreadable"))
            continue
        bit = f"{len(parts[kind])} {word}"
        if kind in _ON_COUNT:
            vi, en, test = _ON_COUNT[kind]
            bit += f" ({sum(1 for x in parts[kind] if test(x))} {pick(vi, en)})"
        bits.append(bit)
    return f"{pick('Tổng quan', 'Overview')}: {', '.join(bits)}."


def _attention(parts: dict, unread: set, pick: Pick) -> list[str]:
    out = []
    if not unread & {"agents", "workflows"}:
        have = {_slug(a) for a in parts["agents"]} - {""}
        callers: dict[str, set] = {}
        for workflow in parts["workflows"]:
            for who in _names(workflow.get("agents")):
                callers.setdefault(who, set()).add(_slug(workflow))
        missing = sorted(set(callers) - have)
        if missing:
            label = pick("Quy trình gọi cộng sự không tồn tại",
                         "Workflows call agents that do not exist")
            source = ", ".join(sorted(set().union(*(callers[m] for m in missing)) - {""}))
            out.append(f"- {label}: {', '.join(missing)} ({pick('gọi từ', 'called from')}: {source})")
        if have - set(callers):
            label = pick("Cộng sự chưa quy trình nào dùng", "Agents no workflow uses")
            out.append(f"- {label}: {', '.join(sorted(have - set(callers)))}")
    for kind, label, test in (
            ("skills", pick("Kỹ năng đang tắt", "Skills that are disabled"),
             lambda x: not _skill_on(x)),
            ("loops", pick("Việc lặp tự tạm dừng vì lỗi", "Loops auto-paused after errors"),
             lambda x: bool(x.get("paused"))),
            ("plugins", pick(f"Plugin bị chặn bởi cài đặt máy chủ {GATE_ENV}",
                             f"Plugins blocked by server setting {GATE_ENV}"),
             lambda x: _plugin_state(x) == "blocked"),
            ("plugins", pick("Plugin bị lỗi", "Plugins with an error"),
             lambda x: _plugin_state(x) == "error")):
        hits = [_slug(x) for x in parts[kind] if test(x)]
        if hits and kind not in unread:
            out.append(f"- {label}: {', '.join(hits)}")
    return out


def _split(inventory: Any) -> tuple[dict, set]:
    """Lists per kind, plus the kinds the caller could not read (present but not a list)."""
    inventory = inventory if isinstance(inventory, Mapping) else {}
    parts, unread = {}, set()
    for kind in KINDS:
        raw = inventory.get(kind)
        listed = isinstance(raw, (list, tuple))
        parts[kind] = [_record(x) for x in raw] if listed else []
        if raw is not None and not listed:
            unread.add(kind)
    return parts, unread


def counts(inventory: Any) -> dict[str, int]:
    return {kind: len(items) for kind, items in _split(inventory)[0].items()}


def render(inventory: Any, default_group: str = "Chung", *, pick: Pick) -> str:
    """The whole index text. Pure: same inventory and language, same text, no dates."""
    parts, unread = _split(inventory)
    bodies = {}
    for kind in KINDS:
        try:
            bodies[kind] = None if kind in unread else _section(kind, parts[kind], default_group, pick)
        except Exception:   # one unreadable part must not cost the others
            bodies[kind] = None
            unread.add(kind)
    lines = [pick("# Mục lục của Naota", "# Naota index"), "",
             "> " + pick("Phần mềm Naota tự viết file này từ các file trong bộ não. Đừng sửa tay:"
                         " lần viết lại sau sẽ ghi đè lên.",
                         "Written by the Naota software from this brain's files. Do not edit by hand:"
                         " every rebuild overwrites this file."),
             "> " + pick("Hãy đọc trước khi tạo cộng sự, kỹ năng, quy trình, việc lặp hay plugin,"
                         " để không tạo trùng.",
                         "Read it before creating an agent, skill, workflow, loop or plugin,"
                         " so nothing is created twice."), "", _overview(parts, unread, pick)]
    for kind in KINDS:
        word = pick(*KIND_WORDS[kind])
        lines += ["", HEADINGS[kind], ""]
        if bodies[kind] is None:
            lines.append(pick(
                f"Lần này không đọc được phần {word}. Đừng coi là bộ não này chưa có {word} nào.",
                f"Could not be read on this rebuild. Do not assume this brain has no {word}."))
        elif not bodies[kind]:
            lines.append(pick(f"Chưa có gì. Bộ não này chưa có {word} nào, không phải kê thiếu.",
                              f"None. This brain has no {word} yet; this list is complete."))
        else:
            lines += bodies[kind]
    attention = _attention(parts, unread, pick)
    if attention:
        lines += ["", pick("## Chỗ cần xem", "## Needs attention"), ""] + attention
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- files

def index_file(brain: Any) -> Path:
    return Path(brain) / "Naota" / "index.md"


def atomic_write(path: Path, text: str) -> None:
    """Default writer: temp file in the same folder, then one rename. UTF-8, LF."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _read(path: Path) -> str | None:
    try:   # text mode: CRLF and LF compare equal, whatever the caller's writer did on Windows
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeError):
        return None


def _stat(path: Any) -> tuple[int, int] | None:
    try:
        st = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    return st.st_mtime_ns, st.st_size


def _is_locked(path: str) -> bool:
    """True when this account may not list the folder or read the file. Never opens a file."""
    try:
        os.scandir(path).close()
        return False
    except NotADirectoryError:
        # A file. Windows still shows time and size of a denied one, and os.access says yes;
        # asking whether it is a link needs a real handle on it, without reading a byte.
        try:
            os.readlink(path)
        except PermissionError:
            return True
        except (OSError, ValueError):
            pass   # the normal answer: not a link
        return os.path.exists(path) and not os.access(path, os.R_OK)
    except FileNotFoundError:
        return False
    except OSError:
        return True


def _paths(value: Any) -> list:
    return [value] if isinstance(value, (str, os.PathLike)) else list(value or ())


class _View:
    """What one look at a brain shows: state of each index source, and the places it could not see."""

    def __init__(self) -> None:
        self.files: dict[str, tuple] = {}
        self.blind: set[str] = set()

    def file(self, path: str) -> None:
        try:
            state = _stat(path)
        except OSError:
            self.blind.add(path)
            return
        if state:
            self.files[path] = state

    def folder(self, root: Any, names: tuple = ()) -> None:
        """The .md files right inside root or, with `names`, those files in each of its subfolders.

        Named files are asked for directly, so whatever else a skill carries costs nothing.
        """
        root = os.fspath(root)
        try:
            with os.scandir(root) as listing:
                for entry in listing:
                    try:
                        if names:
                            if entry.name != DISABLED_DIR and entry.is_dir():
                                for name in names:
                                    self.file(os.path.join(entry.path, name))
                        elif entry.name.lower().endswith(".md") and not entry.is_dir():
                            st = entry.stat()   # on Windows this comes free with the listing
                            self.files[entry.path] = (st.st_mtime_ns, st.st_size)
                    except FileNotFoundError:
                        continue   # vanished between listing and stat
                    except OSError:
                        self.blind.add(entry.path)
        except (FileNotFoundError, NotADirectoryError):
            return   # a missing folder is a normal state, not an error
        except OSError:
            self.blind.add(root)

    def _outside(self, paths: Iterable[str]) -> set:
        return {p for p in paths if p not in self.blind
                and not any(p.startswith(os.path.join(b, "")) for b in self.blind)}

    def differs(self, old: "_View") -> bool:
        """Is there news since `old`? A place that cannot be seen now is not news by itself."""
        if self.files == old.files and self.blind == old.blind:
            return False
        if self._outside(old.blind):
            return True   # readable again, or gone
        return ({p: self.files[p] for p in self._outside(self.files)}
                != {p: old.files[p] for p in self._outside(old.files)})

    def locked(self) -> tuple:
        """Sources whose state shows but which the caller could not have read. For rebuilds only."""
        return tuple(p for p in {*self.files, *map(os.path.dirname, self.files)} if _is_locked(p))


@dataclass
class _Seen:
    view: _View
    locked: tuple   # looked at again on every pass, so that unlocking them is noticed
    index: tuple | None
    mark: Any
    at: float
    ok: bool


class BrainIndex:
    """Builds the index on request and keeps every brain's index fresh from a timer."""

    def __init__(self, *, inventory: Callable[[Path], Mapping], brains_dir: Callable[[], Any],
                 pick: Pick, file_pick: Pick, loop_brains: Callable[[], Iterable] | None = None,
                 folders: Callable[[Path], Mapping] | None = None,
                 shared_mark: Callable[[], Any] | None = None,
                 write_atomic: Callable[[Path, str], None] = atomic_write,
                 run_readonly: Callable[..., str] | None = None, read_tools: Iterable[str] = (),
                 missing_claude: Any = None, default_group: str = "Chung",
                 clock: Callable[[], float] = time.monotonic):
        # pick answers whoever is asking; file_pick follows the machine's setting, so two
        # visitors with two languages cannot make the file flip back and forth.
        self.inventory, self.brains_dir = inventory, brains_dir
        self.pick, self.file_pick = pick, file_pick
        self.loop_brains, self.folders, self.shared_mark = loop_brains, folders, shared_mark
        self.write_atomic, self.run_readonly = write_atomic, run_readonly
        self.read_tools, self.missing_claude = tuple(read_tools), missing_claude
        self.default_group, self.clock = default_group, clock
        self._busy = threading.Lock()
        self._seen: dict[Any, _Seen] = {}      # lives in memory only: a restart rebuilds all
        self._waiting: dict[Any, float] = {}   # when each due brain started waiting

    # ------------------------------------------------------------ on request

    def rebuild(self, brain: Any) -> Outcome:
        """Rebuild this brain's index now. Never raises."""
        return self._build(brain, None, make_dir=True)

    def _build(self, brain: Any, inventory: Any, make_dir: bool) -> Outcome:
        try:
            brain = Path(brain)
            text = render(self.inventory(brain) if inventory is None else inventory,
                          self.default_group, pick=self.file_pick)
            target = index_file(brain)
            if _read(target) == text:
                return Outcome("unchanged", text=text)
            if make_dir:
                target.parent.mkdir(exist_ok=True)   # no parents: never invent a brain
            elif not target.parent.is_dir():
                raise FileNotFoundError("the Naota folder is gone")
            self.write_atomic(target, text)
            return Outcome("written", text=text)
        except Exception as error:
            return Outcome("failed", reason=_short(f"{type(error).__name__}: {error}"))

    def _named(self, name: str | None) -> Path | None:
        """Folder of a brain named in a URL; None when the name could leave the brains folder."""
        name = name or DEFAULT_BRAIN
        if name.startswith(".") or any(ch in name for ch in "/\\:"):
            return None
        return Path(self.brains_dir()) / name

    def index_endpoint(self, brain: str | None = None) -> dict:
        inventory, content = None, ""
        try:
            path = self._named(brain)
            if path is not None:
                try:
                    inventory = self.inventory(path)
                    result = self._build(path, inventory, make_dir=True)
                except Exception:
                    result = Outcome("failed")
                content = result.text if result.ok else (_read(index_file(path)) or "")
        except Exception:
            pass
        return {"ok": True, "content": content, "counts": counts(inventory)}

    def lint(self, brain: Any) -> dict:
        """Ask Claude Code to check the brain's wiki, read-only. Returns the endpoint body."""
        if not Path(brain).is_dir():
            return {"ok": False, "error": self.pick("Không tìm thấy bộ não này.",
                                                    "This brain was not found.")}
        tools = [t for t in self.read_tools if t not in NOT_READ_ONLY and not t.startswith("mcp__")]
        prompt = LINT_PROMPT + "\n" + self.pick("Write the whole report in Vietnamese.",
                                                "Write the whole report in English.")
        try:
            if self.run_readonly is None:
                raise ClaudeCodeMissing()
            report = self.run_readonly(prompt=prompt, cwd=Path(brain), tools=tools)
        except (ClaudeCodeMissing, FileNotFoundError):
            text = self.missing_claude() if callable(self.missing_claude) else self.missing_claude
            return {"ok": False, "error": text or self.pick(
                "Máy chủ này chưa có Claude Code. Cài Claude Code, đăng nhập, rồi thử lại.",
                "Claude Code is not installed on this server. Install it, sign in, then try again.")}
        except Exception as error:
            return {"ok": False, "error": _short(str(error) or type(error).__name__)}
        return {"ok": True, "report": str(report)}

    def lint_endpoint(self, brain: str | None = None) -> dict:
        try:
            path = self._named(brain)
        except Exception:
            path = None
        if path is None:
            return {"ok": False, "error": self.pick("Không tìm thấy bộ não này.",
                                                    "This brain was not found.")}
        return self.lint(path)

    def router(self):
        from fastapi import APIRouter   # imported late: the rest works without FastAPI
        api = APIRouter()

        @api.get("/naota/index")
        def naota_index(brain: str = DEFAULT_BRAIN) -> dict:   # plain def: runs off the event loop
            return self.index_endpoint(brain)

        @api.get("/lint")
        def lint(brain: str = DEFAULT_BRAIN) -> dict:
            return self.lint_endpoint(brain)

        return api

    # ------------------------------------------------------------ the watch

    def start_sweep(self) -> threading.Thread:
        """For a timer that must not block: run one sweep on its own thread."""
        thread = threading.Thread(target=self.sweep, name="naota-index-sweep", daemon=True)
        thread.start()
        return thread

    def sweep(self) -> list[str]:
        """One pass over all brains. Returns the brains rebuilt successfully in this pass."""
        if not self._busy.acquire(blocking=False):
            return []   # a pass is already running: do not queue behind it
        try:
            return self._sweep()
        except Exception:
            return []   # the timer must survive anything
        finally:
            self._busy.release()

    def _sweep(self) -> list[str]:
        now = self.clock()
        try:
            mark = self.shared_mark() if self.shared_mark else ""
        except Exception:
            mark = ""
        brains = self._brains()
        for table in (self._seen, self._waiting):
            for gone in set(table) - set(brains):
                del table[gone]   # forgotten: if it comes back it is a new brain
        due = []
        for key, path in brains.items():
            try:
                view, index = self._look(path)
            except Exception:
                continue   # the brain folder itself cannot be seen: leave it as it was
            seen = self._seen.get(key)
            if (seen and seen.ok and seen.index == index and seen.mark == mark
                    and now - seen.at < PERIODIC_REBUILD_S and not view.differs(seen.view)
                    and all(map(_is_locked, seen.locked))):
                seen.view = view   # remembers a place that went dark, so its return is news
                self._waiting.pop(key, None)
                continue
            retry = seen is not None and not seen.ok
            due.append((seen is not None, retry, self._waiting.setdefault(key, now), path, key, view))
        # Never tried first, then longest waiting; retries last so broken brains cannot fill a pass.
        due.sort(key=lambda item: item[:4])
        done = []
        for _, _, _, path, key, view in due[:BRAINS_PER_SWEEP]:
            locked = view.locked()
            result = self._build(path, None, make_dir=False)
            # Files as seen BEFORE the build, the index as it is AFTER: our own write is
            # not news, but anything that changed while we built still is.
            self._seen[key] = _Seen(view, locked, self._index_state(path), mark, now, result.ok)
            if result.ok:
                self._waiting.pop(key, None)
                done.append(path)
            else:
                self._waiting[key] = now   # retried next pass, behind the other retries
        return done

    def _brains(self) -> dict[Any, str]:
        """Every brain to watch, once each, keyed by the identity of its folder."""
        candidates: list[str] = []
        try:
            with os.scandir(self.brains_dir()) as listing:
                candidates += [e.path for e in listing if not e.name.startswith(".")]
        except Exception:
            pass
        try:
            candidates += [os.fspath(p) for p in (self.loop_brains() if self.loop_brains else ())]
        except Exception:
            pass   # the loop side is down: the brains folder alone is enough
        found: dict[Any, str] = {}
        for path in candidates:
            try:
                st = os.stat(path)
                if not stat.S_ISDIR(st.st_mode) or not os.path.isdir(os.path.join(path, "Naota")):
                    continue   # the watch never creates Naota in a plain folder
                # Same folder under two spellings (case, .., links) has one identity.
                key = (st.st_dev, st.st_ino) if st.st_ino else os.path.normcase(os.path.realpath(path))
            except OSError:
                continue
            found.setdefault(key, path)
        return found

    @staticmethod
    def _index_state(brain: str) -> tuple | None:
        try:
            return _stat(os.path.join(brain, "Naota", "index.md"))
        except OSError:
            return (-1, -1)   # there, but not visible: not the same as deleted

    def _look(self, brain: str) -> tuple[_View, tuple | None]:
        """Look at every index source of one brain. Raises only if the brain itself cannot be listed."""
        os.scandir(brain).close()
        view = _View()
        try:
            given = self.folders(Path(brain)) if self.folders else {}
        except Exception:   # unknown for now: watch the usual places, rebuild once it answers
            given = {}
            view.blind.add("folders()")
        for kind, names in (("agents", ()), ("workflows", ()), ("plugins", PLUGIN_FILES)):
            for root in _paths(given.get(kind, os.path.join(brain, kind))):
                view.folder(root, names)
        for root in _paths(given.get("skills", [os.path.join(brain, rel) for rel in SKILL_ROOTS])):
            view.folder(root, ("SKILL.md",))
            view.folder(os.path.join(root, DISABLED_DIR), ("SKILL.md",))
        view.folder(os.path.join(brain, "Naota", "loops"))
        view.file(os.path.join(brain, "Naota", "loop-state.json"))
        return view, self._index_state(brain)
