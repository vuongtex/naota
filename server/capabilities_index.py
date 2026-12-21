"""What a brain can do, written down where every engine can read it.

Naota/index.md is to the operations layer what wiki/index.md is to knowledge: one file that lists
the brain's agents, skills, workflows, loops and plugins, so any engine learns in a single read
what this brain can do. It is generated from the files and never edited by hand (so it cannot
drift), and it is written only when its text changes, which keeps git quiet. The scheduler keeps
it fresh through an `ops_index_watch.IndexWatcher` that compares cheap stat signatures.

Also here, two read-only routes: GET /lint (a wiki health check by Claude) and GET
/naota/index.

Gathering what a brain holds (`_gather_capabilities`) stays in main.py, together with the
system prompt lines built from it: improvement_trial_dashboard proves those exact functions are
the code on disk of main.py. main.py passes them in through `CapabilityDeps` and imports the
helpers here back under their old names."""

import contextlib
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Query

import claude_cli
import ops_index_watch
import plugins_host


class CapabilityDeps(NamedTuple):
    """Callables are lambdas in main.py, so a main name replaced by a test is seen at once."""

    brain_root: Callable[[str], str]  # main._brain_root
    agents_dir: Callable[[str], Path]  # main._agents_dir
    workflows_dir: Callable[[str], Path]  # main._workflows_dir
    default_group: str  # group of skills and workflows that name none
    loop_feature: Callable[[], Any]
    brains_dir: Callable[[], Any]  # BRAINS_DIR, read on every sweep
    atomic_write_text: Callable[[Path, str], None]
    claude_engine: Callable[..., Any]
    empty_mcp_file: Callable[[], str]
    system_prompt: Callable[[], str]
    readonly_tools: list
    gather_capabilities: Callable[..., dict]  # main._gather_capabilities, itself replaceable


class _Wiring:
    deps: CapabilityDeps = None


_wiring = _Wiring()
app = APIRouter()


def _deps() -> CapabilityDeps:
    return _wiring.deps


def _brain_root(brain: str) -> str:
    return _deps().brain_root(brain)


def _agents_dir(brain: str) -> Path:
    return _deps().agents_dir(brain)


def _workflows_dir(brain: str) -> Path:
    return _deps().workflows_dir(brain)


_LINT_TASK = (
    "LINT - quét folder Wiki của vault, tìm 8 loại vấn đề: mâu thuẫn, stale claim, orphan "
    "page, missing page, broken wikilink, trùng lặp, gap (vùng kiến thức mỏng), open-question "
    "chưa lấp.\nCHỈ liệt kê DANH SÁCH CHECK ngắn gọn theo nhóm (không tự sửa). Mỗi mục 1 dòng. "
    "Tiếng Việt. Nếu Wiki sạch thì nói rõ.")


@app.get("/lint")
async def lint(brain: str = Query("brain")):
    """Wiki health check, read only: Claude lists problems of 8 kinds and fixes nothing."""
    deps = _deps()
    checker = deps.claude_engine(system_prompt=deps.system_prompt(), cwd=_brain_root(brain),
                                 tag="lint", allowed_tools=deps.readonly_tools)
    no_servers = deps.empty_mcp_file()
    if no_servers:
        checker.mcp_config, checker.mcp_strict = no_servers, True
    checker.disallowed_tools = ["Bash", "WebFetch", "WebSearch", "Task"]
    if not checker.is_available():
        return dict(ok=False, error=claude_cli.cau_thieu_cli("claude", "Claude"))
    report = ""
    async for event in checker.query(_LINT_TASK):
        if event["type"] == "error":
            return dict(ok=False, error=event["content"][:200])
        if event["type"] == "final":
            report = event.get("content", "")
    return dict(ok=True, report=report)


# ---- Rendering ------------------------------------------------------------------------------

_NONE_YET = "_(chưa có)_"


def _by_group(items) -> dict:
    """Skills and workflows by group: an old brain has dozens, and one flat list is hard to scan
    for the model as much as for a person."""
    groups: dict = {}
    for item in items:
        groups.setdefault(item.get("group") or _deps().default_group, []).append(item)
    return groups


def _agent_lines(agents) -> list:
    # An agent may carry several tags, so the list is not split by tag (that would repeat it).
    rows = []
    for agent in agents:
        bits = [f"model {agent['model']}"] if agent["model"] else []
        if agent["skills"]:
            bits.append("skills: " + ", ".join(agent["skills"]))
        if agent.get("tags"):
            bits.append("tags: " + ", ".join(agent.get("tags") or []))
        tail = "".join(" · " + bit for bit in bits)
        rows.append(f"- **{agent['name']}** (`{agent['slug']}`) - {agent['role']}{tail}")
    return rows or [_NONE_YET]


def _skill_lines(skills) -> list:
    rows = []
    groups = _by_group(skills)
    for group in sorted(groups):
        rows.append(f"### {group}")
        for skill in groups[group]:
            off = "" if skill["enabled"] else " · [TẮT]"
            rows.append(f"- **{skill['name']}** (`{skill['slug']}`){off} - {skill['description']}")
    return rows or [_NONE_YET]


def _workflow_lines(flows) -> list:
    rows = []
    groups = _by_group(flows)
    for group in sorted(groups):
        # A heading only helps with several groups; a new brain has just the default one.
        if len(groups) > 1:
            rows.append(f"### {group}")
        for flow in groups[group]:
            chain = " -> ".join(name for name in flow["agents"] if name)
            about = f" · {flow['description']}" if flow["description"] else ""
            rows.append(f"- **{flow['name']}** (`{flow['slug']}`) - {flow['status']} · {flow['n_steps']} bước "
                        f"[{chain}]{about}")
    return rows or [_NONE_YET]


def _loop_lines(loops) -> list:
    rows = []
    for loop in loops:
        state = "⚠ tự tạm dừng" if loop["paused"] else ("bật" if loop["enabled"] else "tắt")
        rows.append(f"- **{loop['name']}** (`{loop['slug']}`) - {state} · {loop['goal']}/{loop['mode']} "
                    f"· mỗi {loop['interval_min']} phút")
    return rows or [_NONE_YET]


def _plugin_state(plugin) -> str:
    if plugin.get("loaded"):
        return "chạy"
    if plugin.get("gated"):
        return "⚠ tắt bằng env NAOTA_ENABLE_USER_PLUGINS=false"
    return "⚠ lỗi" if plugin.get("error") else "tắt"


def _plugin_lines(plugins) -> list:
    if not plugins:
        return []
    rows = ["\n## Plugins (tool/hook native cho mọi engine)"]
    for plugin in plugins:
        extra = ""
        if plugin.get("tools"):
            extra += " · tools: " + ", ".join(plugin["tools"])
        if plugin.get("hooks"):
            extra += " · hooks: " + ", ".join(plugin["hooks"])
        if plugin.get("description"):
            extra += f" · {plugin['description']}"
        rows.append(f"- **{plugin['name']}** (`{plugin['slug']}`) - {plugin['source']}/{_plugin_state(plugin)}"
                    f"{extra}")
    return rows


def _health_lines(caps: dict) -> list:
    """A small lint of the operations layer, shown only when something is off."""
    agents, flows = caps["agents"], caps["workflows"]
    plugins = caps.get("plugins", [])
    known = {agent["slug"] for agent in agents}
    used = {name for flow in flows for name in flow["agents"] if name}
    flags = [
        ("- Workflow trỏ agent KHÔNG tồn tại: ", sorted(name for name in used if name not in known)),
        ("- Agent chưa workflow nào dùng: ", sorted(slug for slug in known if slug not in used)),
        ("- Skill đang tắt: ", [skill["slug"] for skill in caps["skills"] if not skill["enabled"]]),
        ("- Loop tự tạm dừng (cần xem): ", [loop["slug"] for loop in caps["loops"] if loop["paused"]]),
        ("- Plugin bật nhưng máy này tắt plugin người dùng (NAOTA_ENABLE_USER_PLUGINS=false): ",
         [plugin["slug"] for plugin in plugins if plugin.get("gated")]),
        ("- Plugin lỗi nạp: ", [plugin["slug"] for plugin in plugins if plugin.get("error")]),
    ]
    found = [label + ", ".join(names) for label, names in flags if names]
    return ["\n## Cờ sức khoẻ", *found] if found else []


def _render_naota_index(caps: dict) -> str:
    """The text of Naota/index.md for the gathered capabilities."""
    agents, skills, flows, loops = caps["agents"], caps["skills"], caps["workflows"], caps["loops"]
    plugins = caps.get("plugins", [])
    flows_on = sum(1 for flow in flows if flow["status"] == "active")
    loops_on = sum(1 for loop in loops if loop["enabled"])
    plugins_running = sum(1 for plugin in plugins if plugin.get("loaded"))
    head = [
        "# Naota Index (tầng vận hành)",
        "",
        "> Tự sinh từ file - ĐỪNG sửa tay. Chỉ mục mọi năng lực của Naota trong brain này để bất kỳ "
        "AI/engine đọc 1 chỗ là hiểu Naota làm được gì. Song song `wiki/index.md` (tri thức).",
        "",
        f"**Tổng quan:** {len(agents)} agents · {len(skills)} skills · "
        f"{len(flows)} workflows ({flows_on} bật) · {len(loops)} loops ({loops_on} bật) · "
        f"{len(plugins)} plugins ({plugins_running} chạy)",
        "",
    ]
    body = (["## Agents", *_agent_lines(agents), "\n## Skills", *_skill_lines(skills),
             "\n## Workflows", *_workflow_lines(flows), "\n## Loops", *_loop_lines(loops)]
            + _plugin_lines(plugins) + _health_lines(caps))
    return "\n".join(head + body) + "\n"


def _naota_index_path(brain) -> Path:
    return Path(_brain_root(brain)) / "Naota" / "index.md"


def rebuild_naota_index(brain: str) -> dict:
    """Regenerate Naota/index.md from the files, writing only when the text changed."""
    try:
        text = _render_naota_index(_deps().gather_capabilities(brain))
        target = _naota_index_path(brain)
        if target.exists() and target.read_text(encoding="utf-8") == text:
            return {"ok": True, "written": False}
        target.parent.mkdir(parents=True, exist_ok=True)
        _deps().atomic_write_text(target, text)
    except Exception as err:
        return {"ok": False, "error": f"{type(err).__name__}: {err}"}
    return {"ok": True, "written": True}


# ---- Keeping every index fresh --------------------------------------------------------------

def _ops_index_signature(root: str) -> str:
    plugins_dir = plugins_host.vault_plugins_dir(root)
    return ops_index_watch.brain_signature(root, _agents_dir(root), _workflows_dir(root), plugins_dir)


OPS_INDEX_WATCH = ops_index_watch.IndexWatcher(
    signature_of=_ops_index_signature, shared_signature=plugins_host.shared_signature,
    rebuild=rebuild_naota_index)


def _brain_folders() -> list:
    """Real brains under BRAINS_DIR: visible folders with Naota/ inside."""
    folders: list = []
    try:
        for child in sorted(Path(_deps().brains_dir()).iterdir()):
            if child.is_dir() and not child.name.startswith(".") and (child / "Naota").is_dir():
                folders.append(str(child))
    except OSError:
        pass
    return folders


def _ops_index_brains() -> list:
    """Resolved roots of every brain whose Naota/index.md is kept fresh, each once: the brains
    under BRAINS_DIR plus those the loop scheduler knows, which may live elsewhere. Sweeping only
    the second group left a brain without loops on the index of the day it was made."""
    found = _brain_folders()
    with contextlib.suppress(Exception):  # brains of the loop scheduler, when it is there
        found += [_brain_root(ident) for ident in _deps().loop_feature().scheduler_brains()]
    unique: list = []
    for folder in found:
        try:
            resolved = str(Path(folder).resolve())
        except OSError:
            continue
        if resolved not in unique and Path(resolved).is_dir():
            unique.append(resolved)
    return unique


def ops_index_sweep() -> list:
    return OPS_INDEX_WATCH.sweep(_ops_index_brains())


@app.get("/naota/index")
def naota_index(brain: str = Query("brain")):
    """Rebuild Naota/index.md and return it, with a count per kind."""
    rebuild_naota_index(brain)
    target = _naota_index_path(brain)
    counts = {kind: len(rows) for kind, rows in _deps().gather_capabilities(brain).items()}
    content = target.read_text(encoding="utf-8") if target.exists() else ""
    return {"ok": True, "content": content, "counts": counts}


def register(server, deps: CapabilityDeps) -> None:
    """Keep the deps and mount GET /lint and GET /naota/index."""
    _wiring.deps = deps
    server.include_router(app)
