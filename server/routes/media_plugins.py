"""Image generation, plugins, the folder picker and GET /config.

Plugins are native tools and hooks shared by every engine, whichever brain the owner picked. A
plugin is a Python folder, plugin.yaml plus plugin.py with register(ctx), in one of three places:

  bundled  <project>/system/plugins/<slug>/   shipped with the app, trusted
  user     <NAOTA_STATE_DIR>/plugins/<slug>/  every brain, the default place to install
  vault    <brain>/plugins/<slug>/            a single brain

User and vault plugins run real code. They load by default; NAOTA_ENABLE_USER_PLUGINS=false turns
them off (the older *_VAULT_* name still works). Switching and removing are recorded outside
the code tree, in STATE_DIR/plugins.json or the plugin's own plugin.yaml.

The folder picker (GET /browse and friends) walks the disk in a worker thread with a cap on
files and on time, because a slow walk on the event loop once starved the healthcheck of a VPS
until Docker marked the app unhealthy and Traefik dropped the whole site.

main.py passes its own names in through `register(..., deps)` and imports back the ones tests
and other code read as `main.<name>`. `_browse_sync` and `_count_md` are replaced by tests, so
the route and the walker reach each other through the deps."""

import asyncio
import os
import string
import time
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import JSONResponse

import config as cfgmod
import image_gen
import localefmt
import mcp_hub
import plugins_host
import routes.plugin_zip as plugin_zip
from note_names import is_note_file, name_key, note_stem

_TRUE_WORDS = ("1", "true", "True", "on")


class MediaPluginsDeps(NamedTuple):
    brain_root: Callable[[str], str]  # main._brain_root
    brains_dir: Callable[[], Any]  # main.BRAINS_DIR, read when the picker asks
    rebuild_index: Callable[[str], dict]
    browse_sync: Callable[..., dict]  # main._browse_sync
    count_md: Callable[..., int]  # main._count_md
    budgets: Callable[[], tuple]  # seconds for (one subfolder, the folder on screen, the listing)


class _Wiring:
    deps: MediaPluginsDeps = None


_wiring = _Wiring()
app = APIRouter()


def _deps() -> MediaPluginsDeps:
    return _wiring.deps


def _quietly(action, fallback=None):
    """`action()`, or `fallback` when it raises: for steps whose failure changes nothing."""
    try:
        return action()
    except Exception:  # noqa: BLE001 - the caller chose a fallback for exactly this
        return fallback


def _brain(brain: str) -> str:
    return _deps().brain_root(brain)


# ---- Images and plugins ---------------------------------------------------------------------

@app.post("/image/generate")
async def image_generate(
        prompt: str = Form(...), aspect_ratio: str = Form("square"), quality: str = Form("medium"),
        brain: str = Form("brain"), images: str = Form("")):
    """Make an image with the signed-in ChatGPT plan and save it under the vault's attachments/.
    For the UI and direct calls; engines use naota_generate_image (plugin image-chatgpt).
    Returns rel_path for embedding.

    `images`: reference images inside the brain, comma or newline separated, so ChatGPT works
    from the real pictures instead of a description."""
    pictures = [part.strip() for part in (images or "").replace("\n", ",").split(",") if part.strip()]
    made = await image_gen.generate_chatgpt(prompt, aspect_ratio, quality, vault_root=_brain(brain),
                                            images=pictures)
    return JSONResponse(made, status_code=200 if made.get("ok") else 400)


@app.get("/plugins")
async def plugins_list(brain: str = Query("brain")):
    """All plugins (bundled, user, vault) with enabled/loaded/gated/error state. Runs no plugin code."""
    root = _brain(brain)
    vault_dir = plugins_host.vault_plugins_dir(root) or ""
    return dict(ok=True, user_gate=plugins_host._env_user_enabled(),
                zip_max_mb=plugin_zip.MAX_UPLOAD // (1024 * 1024),
                global_dir=str(plugins_host.global_plugins_dir()), vault_dir=str(vault_dir),
                plugins=plugins_host.describe(root))


def _bad_request(text: str) -> JSONResponse:
    return JSONResponse({"error": text}, status_code=400)


def _after_plugin_change(result: dict, brain: str):
    """Common end of toggle and remove: the error, or a fresh hub cache and index (plugin and
    builtin tools sit in the hub's route cache)."""
    if not result.get("ok"):
        return _bad_request(result.get("error", localefmt.chu("lỗi", "error")))
    mcp_hub.invalidate_cache()  # the tools appear or vanish at once
    _quietly(lambda: _deps().rebuild_index(brain))
    return result


def _slug_refused(slug: str):
    """The 400 answer for a slug that is not a valid plugin name, None for a good one."""
    good = plugins_host.valid_slug(slug)
    return None if good else _bad_request(localefmt.chu("slug không hợp lệ", "Invalid slug"))


def _owner_refused(request: Request):
    """The 403 for a caller without the owner's browser session, None for the owner.

    Turning a plugin on runs its code in the server, so it asks for what installing one asks for:
    an API token is not enough. Turning one off stays open to a token. While no password is set
    there is no session to hold, and the owner of such a machine goes on using the switch."""
    cookie = request.cookies.get("naota_session", "")
    if not cfgmod.gate_active() or cfgmod.valid_session(cookie):
        return None
    return JSONResponse(
        {"ok": False, "error": localefmt.chu("Bật plugin phải đăng nhập Naota bằng trình duyệt.",
                                             "Turning a plugin on requires signing in to Naota "
                                             "from a browser.")},
        status_code=403)


@app.post("/plugins/toggle")
async def plugins_toggle(
        request: Request, slug: str = Form(...), enabled: str = Form(...),
        brain: str = Form("brain")):
    """Switch a plugin on or off. Bundled ones are recorded in STATE_DIR/plugins.json (app files
    stay untouched), vault ones in their plugin.yaml frontmatter. The hub cache is refreshed so
    the tools appear or vanish at once."""
    refused = _slug_refused(slug)
    if refused:
        return refused
    turn_on = enabled in _TRUE_WORDS
    if turn_on and (refused := _owner_refused(request)):
        return refused
    switched = plugins_host.set_enabled(slug, turn_on, _brain(brain))
    return _after_plugin_change(switched, brain)


@app.post("/plugins/remove")
async def plugins_remove(
        request: Request, slug: str = Form(...), removed: str = Form("1"),
        brain: str = Form("brain")):
    """Remove or reinstall a plugin, bundled ones included.

    Different intent from switching off, and shown differently: off means "not now, keep it in
    sight", removed means "I do not need this", so the card leaves the main list. Files under
    `system/plugins/` are never deleted: the code tree is read only on Docker (EACCES), and on a
    native install `git pull` would bring them back, which is worse than a plugin that is off.
    The choice lives in `STATE_DIR/plugins.json`, survives updates, and reinstalling is one click."""
    refused = _slug_refused(slug)
    if refused:
        return refused
    take_out = removed in _TRUE_WORDS
    # Bringing a plugin back lets it load again, so it asks for the same sign-in as turning it on.
    if not take_out and (refused := _owner_refused(request)):
        return refused
    return _after_plugin_change(plugins_host.set_removed(slug, take_out), brain)


# ---- Folder picker --------------------------------------------------------------------------

BROWSE_MD_CAP = 500  # most .md files counted in one subfolder
BROWSE_HERE_CAP = 1000  # most .md files counted in the folder on screen
_DEEPEST = 8  # levels the counter goes down
# A file cap is not enough on its own: a huge tree with few .md files never reaches it. Picking
# drive C on Windows once left the dialog loading forever (C:\Windows alone is hundreds of
# thousands of entries). So counting also has time budgets, kept in main.py (`budgets` in the
# deps); when time is up the count so far is kept, a lower bound like the cap, and the label is
# dropped when nothing was counted.
_MAX_LISTED = 300


def _hidden(name: str) -> bool:
    return name[:1] in (".", "$")


def _entries(folder: str) -> list:
    """(path, name, is a real folder) for each readable entry; [] for an unreadable folder, so
    only that branch is skipped. A broken entry (dangling symlink, no permission) drops out
    alone."""
    found: list = []
    try:
        with os.scandir(folder) as listing:
            for item in listing:
                kind = _quietly(lambda: item.is_dir(follow_symlinks=False))
                if kind is not None:
                    found.append((item.path, item.name, kind))
    except OSError:  # the folder itself, or one read in the middle of the walk
        pass
    return found


def _count_md(root: str, cap: int, deadline: "float | None" = None, by_name: bool = False) -> int:
    """Number of .md files under `root`, stopping as soon as `cap` is reached.

    An older version sliced a recursive glob, which still walked the whole tree first. On a VPS
    whose /home held brains and other projects that froze the event loop long enough for the
    healthcheck to fail, and the site went 404 while the app was alive.

    Symlinks are not followed (one back to a parent loops forever), depth is capped, and a
    branch that cannot be read is skipped rather than ending the count. `deadline` is a
    time.monotonic() value that caps the time as well. `by_name` counts notes the way the brain map
    draws them: files that share a name are one dot, so they count once."""
    tally = 0
    seen: set = set()
    to_visit = [(root, 0)]
    while to_visit and (deadline is None or time.monotonic() < deadline):
        folder, depth = to_visit.pop()
        for path, name, is_folder in _entries(folder):
            if not is_folder:
                if is_note_file(name) if by_name else name.endswith(".md"):
                    if by_name:
                        key = name_key(note_stem(name))
                        if key in seen:
                            continue
                        seen.add(key)
                    tally += 1
                    if tally >= cap:
                        return tally
            elif depth < _DEEPEST and not _hidden(name):
                to_visit.append((path, depth + 1))
    return tally


def _la_repo(path) -> bool:
    """Whether a folder is a git repository, by one existence check; git itself never runs.

    The Coding page shows it while browsing, since people pick a folder to work in. In a
    secondary worktree `.git` is a file, so checking for a directory would miss it."""
    return bool(_quietly(lambda: os.path.exists(os.path.join(path, ".git")), False))


def _picker_error(message, path) -> dict:
    return {"error": message, "path": path, "parent": None, "dirs": []}


def _drive_rows() -> list:
    letters = [f"{letter}:\\" for letter in string.ascii_uppercase if os.path.exists(f"{letter}:\\")]
    return [{"name": drive, "path": drive, "md": None, "git": False} for drive in letters]


def _subfolders(path: str, dem_md: bool) -> list:
    """The visible subfolders of `path`, each with its .md count while the time budget lasts
    (none after that; the list itself stays complete)."""
    rows: list = []
    per_folder, _, whole_listing = _deps().budgets()
    budget_end = time.monotonic() + whole_listing
    for name in sorted(os.listdir(path), key=lambda entry: entry.lower()):
        child = os.path.join(path, name)
        if _hidden(name) or not os.path.isdir(child):
            continue  # files, hidden folders and $RECYCLE.BIN are not offered
        tally = None
        left = budget_end - time.monotonic()
        if dem_md and left > 0:
            stop = time.monotonic() + min(per_folder, left)
            tally = _quietly(lambda: _deps().count_md(child, BROWSE_MD_CAP, deadline=stop), 0)
        rows.append({"name": name, "path": child, "md": tally, "git": _la_repo(child)})
        if len(rows) >= _MAX_LISTED:
            break  # enough to show; folders past this would be cut anyway
    return rows  # complete even when the count stopped early


def _listing(path: str, dem_md: bool) -> dict:
    rows = _subfolders(path, dem_md)
    up = os.path.dirname(path.rstrip("\\/")) or None
    if up and os.name == "nt" and len(up) <= 2:
        up = ""  # back to the drive list
    here = None
    if dem_md:
        here_s = _deps().budgets()[1]
        here = _deps().count_md(path, BROWSE_HERE_CAP, deadline=time.monotonic() + here_s)
    return {"path": path, "parent": up, "here_md": here, "git": _la_repo(path), "dirs": rows}


def _browse_sync(path: str, dem_md: bool = True) -> dict:
    """The disk side of /browse, kept apart so it runs in a thread, never on the event loop.

    `dem_md=False` skips the .md count: someone picking a code folder does not need it, and it
    would walk node_modules and .venv to print a label nobody reads."""
    if not path and os.name == "nt":
        return {"path": "", "parent": None, "dirs": _drive_rows()}
    where = path or os.path.expanduser("~")
    if not os.path.isdir(where):
        return _picker_error(localefmt.chu("Không phải thư mục", "Not a folder"), where)
    try:
        return _listing(where, dem_md)
    except PermissionError:  # before the generic case: it has its own sentence
        return _picker_error(localefmt.chu("Không có quyền truy cập", "Access denied"), where)
    except Exception as err:
        return _picker_error(str(err), where)


@app.get("/browse")
async def browse(path: str = Query("", description="Thư mục cần liệt kê; rỗng = ổ đĩa/gốc"),
                 md: int = Query(1, description="1 = đếm file .md (chọn brain); 0 = bỏ đếm "
                                                "(chọn thư mục code)")):
    """List a folder. By default each subfolder carries its .md count (for picking a brain);
    `md=0` returns only names plus the `git` flag, which is what the Coding page uses.

    The disk walk happens in a thread so the event loop keeps serving the healthcheck and other
    requests whatever the folder size (see _count_md for the VPS 404 incident)."""
    return await asyncio.to_thread(_deps().browse_sync, path, bool(md))


def _folder_name(folder: str) -> str:
    return os.path.basename(folder.rstrip("\\/")) or folder


@app.get("/browse/starts")
async def browse_starts(
        brain: str = Query("", description="Brain đang mở; rỗng = brain mặc định")):
    """Starting points for the folder picker, instead of opening straight in the home folder.

    On a VPS the home folder usually holds only hidden files, which /browse filters out, so the
    picker opened empty and people had to type the path by hand. These places cover most real
    needs: the open brain (to edit its skills/agents/scripts), the folder holding every brain,
    and the home folder (where code usually lives). Windows also gets its drive letters, since
    home there does not lead to D: or E:.

    Only places that exist, each once: an entry that only leads to an error is worse than none."""

    def places_on_disk() -> dict:
        found: list[dict] = []

        def add(label, where, note=""):
            folder = _quietly(lambda: os.path.abspath(str(where or "")), "")
            if not folder or not os.path.isdir(folder):
                return  # a place that does not exist is not offered
            key = os.path.normcase(folder)
            if all(os.path.normcase(place["duong_dan"]) != key for place in found):
                found.append({"ten": label, "duong_dan": folder, "ghi_chu": note,
                              "git": _la_repo(folder)})

        opened = _brain(brain)
        add(_folder_name(opened), opened, "brain")
        brains_home = _deps().brains_dir()
        add(_folder_name(str(brains_home)), brains_home, "brains")
        add("~", os.path.expanduser("~"), "home")
        for drive in (string.ascii_uppercase if os.name == "nt" else ""):
            add(f"{drive}:\\", f"{drive}:\\", "drive")
        return {"diem": found}

    return await asyncio.to_thread(places_on_disk)


@app.get("/path/exists")
async def path_exists(
        path: str = Query("", description="Đường dẫn tuyệt đối cần kiểm tra")):
    """Cheap check (os.path only) whether a path is still a folder. The brain dropdown uses it to
    forget outside folders (📁) deleted from disk out of localStorage. Read only and no listing
    (unlike /browse), so it can be called for many entries while the page loads."""
    target = (path or "").strip()
    if target == "":
        return {"path": target, "exists": False, "is_dir": False}
    # A strange path or a drive that went away is unknown (None) rather than gone, so the page
    # keeps the entry instead of dropping it on a guess.
    there, folder = _quietly(lambda: (os.path.exists(target), os.path.isdir(target)), (None, None))
    return {"path": target, "exists": there, "is_dir": folder}


@app.get("/config")
async def config():
    workspace = cfgmod.read_settings().get("workspace_name") or os.getenv("WORKSPACE_NAME", "NAOTA")
    env = os.getenv
    return dict(workspace_name=workspace, user_name=env("USER_NAME", localefmt.chu("Bạn", "You")),
                tts_voice=env("TTS_VOICE", "en-US-EmmaMultilingualNeural"), tts_rate=env("TTS_RATE", "+5%"))


def register(server, deps: MediaPluginsDeps) -> None:
    """Keep the deps and mount the image, plugin, folder picker and /config routes."""
    _wiring.deps = deps
    server.include_router(app)
