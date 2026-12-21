"""The app's version and the in-app Update button.

How an update happens depends on the install:

* docker: Watchtower replaces the container when it is reachable on the compose network; when it
  is not, the page explains how to redeploy. An image built by hand and loaded onto a VPS lives in
  no registry, so pulling can never update it, and that is said plainly.
* windows / native (a git checkout): a detached updater.py stops the server, pulls, installs,
  starts it again, checks its health and rolls back on failure. That half stays in main.py as
  `_update_git_checkout`, since a test names that function as the one allowed to open a window.

The progress of an update lives in update_state.json and update.log, which both survive the
restart, so the page can still show the result once the server is back.

main.py passes its names in through `AppUpdateDeps` and imports these helpers back under their
old names. The steps of an update call each other through the deps, because tests replace
`main._read_version`, `main._watchtower_post` and friends and expect the whole chain to see it."""

import asyncio
import contextlib
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter
from fastapi.responses import JSONResponse

import config as cfgmod
import deploy_info
import localefmt
import winproc

GITHUB_REPO = "vuongtex/naota"
_REDEPLOY = "docker compose up -d --pull always"
# Phases of an update that is still under way. A claim in one of them blocks a second click.
UPDATE_ACTIVE = {"preparing", "pulling", "installing", "restarting", "health_check", "rolling_back"}
# Strong references to fire-and-forget update tasks, so the garbage collector cannot drop one.
UPDATE_TASKS: set = set()
# What GHCR may answer for a tag: an OCI or Docker index, or a single-platform manifest.
_ACCEPTED_MANIFESTS = ", ".join(
    f"application/vnd.{kind}+json" for kind in (
        "oci.image.index.v1", "docker.distribution.manifest.list.v2",
        "docker.distribution.manifest.v2", "oci.image.manifest.v1"))


class AppUpdateDeps(NamedTuple):
    """Every step is a lambda in main.py that looks its name up on each call."""

    project_root: Path
    read_state: Callable[[], dict]  # update_state.json
    write_state: Callable[[dict], Any]
    is_newer: Callable[[Any, Any], bool]  # version a is above version b
    version_key: Callable[[Any], Any]  # sortable form of a version, falsy when it is not one
    remote_releases: Callable[..., Any]  # the changelog's cached release list (async)
    remote_log: Callable[[], dict]  # its cache record, with the time of the last fetch
    read_version: Callable[[], str]  # main._read_version
    deploy_mode: Callable[[], str]  # main._deploy_mode
    watchtower_problem: Callable[[], Any]  # main._watchtower_ly_do
    watchtower_reachable: Callable[[], Any]  # main._watchtower_reachable
    watchtower_post: Callable[[str], Any]  # main._watchtower_post
    watchtower_update: Callable[[str, str], Any]  # main._watchtower_update
    latest_remote_version: Callable[..., Any]  # main._latest_remote_version
    docker_image_published: Callable[[str], Any]  # main._docker_image_published
    update_core: Callable[[], Any]
    update_git_checkout: Callable[[str, str, Any], Any]  # stays in main.py


class _Wiring:
    deps: AppUpdateDeps = None


_wiring = _Wiring()
app = APIRouter()


def _deps() -> AppUpdateDeps:
    return _wiring.deps


def _now_iso() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


# ---- Where this install stands --------------------------------------------------------------

def read_version() -> str:
    """The VERSION file of the install, "0.0.0" when it is missing, empty or unreadable."""
    stamp = _deps().project_root / "VERSION"
    text = ""
    with contextlib.suppress(Exception):
        text = stamp.read_text(encoding="utf-8").strip() if stamp.exists() else ""
    return text or "0.0.0"


# deploy_info holds the real code so ollama_local.py can use it without a cycle through main.py;
# these keep the names the updater and the rest of main.py know.
def deploy_mode() -> str:
    """docker | windows | native, which decides how an update is applied."""
    return deploy_info.deploy_mode()


def host_platform() -> str:
    """windows | mac | linux: the real platform for the UI label (a Mac is "native" too, but
    without systemd)."""
    return deploy_info.host_platform()


def _git_out(root: str, *args: str) -> "str | None":
    """Standard output of a successful `git -C root ...` run with no console window, None when
    git fails or cannot run."""
    with contextlib.suppress(Exception):
        done = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True,
                              timeout=10, creationflags=winproc.no_window())
        if done.returncode == 0:
            return done.stdout or ""
    return None


def is_git_checkout(root: str) -> bool:
    return "true" in (_git_out(root, "rev-parse", "--is-inside-work-tree") or "").lower()


def _git_head(root: str) -> str:
    """The checked-out commit, "" outside a git checkout."""
    return (_git_out(root, "rev-parse", "HEAD") or "").strip()


async def watchtower_reachable() -> bool:
    """Whether the Watchtower container runs with its API port open (docker only, host
    'watchtower' on the compose network). WATCHTOWER_TOKEN is always set by compose, so it proves
    nothing and the port is probed instead. Only a TCP connection is made, never an HTTP request:
    Watchtower's /v1/update starts an update even on GET."""
    problem = await _deps().watchtower_problem()
    return problem == ""


async def watchtower_problem() -> str:
    """"" when Watchtower runs and self-update works, otherwise a reason code.

    Codes rather than a bool, because owners asked why some VPS had no Update button. Both cases
    are by design, and one vague sentence made them look like a broken machine. Every Naota
    compose file (VPS and Hostinger) starts Watchtower, which is what gives the codes their
    meaning; read this before changing the dashboard's wording:

    - no_token: WATCHTOWER_TOKEN is missing although every compose file sets it, so the stack came
      from an OLD or hand-written compose file. Fix: take the new compose file and redeploy
      (Redeploy on Hostinger, `docker compose up -d --pull always` on a VPS).
    - watchtower_off: the token is there but the container does not answer. Either the old stack
      put Watchtower under `profiles: ["update"]`, which `docker compose up -d` never starts, or
      it keeps restarting: the `containrrr/watchtower` image of old compose files speaks Docker
      API 1.25, which new engines refuse ("client version 1.25 is too old"). That was once taken
      for a socket permission problem; the `<name>-watchtower` container log is the real
      evidence. Either way: redeploy with the new compose file.

    In both cases the app is alive and only the button is missing; never show them as errors."""
    if not os.getenv("WATCHTOWER_TOKEN"):
        return "no_token"
    connecting = asyncio.open_connection("watchtower", 8080)
    try:
        _, writer = await asyncio.wait_for(connecting, timeout=4)
    except Exception:  # noqa: BLE001 - no such host or connection refused: it is not running
        return "watchtower_off"
    with contextlib.suppress(Exception):
        writer.close()  # the handshake worked: Watchtower is listening
    return ""


async def _version_on_main():
    """(VERSION on the main branch or None, the reason it could not be read or None)."""
    url = f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/VERSION"
    try:
        import httpx

        async with httpx.AsyncClient(timeout=8) as http:
            reply = await http.get(url)
    except Exception as err:  # noqa: BLE001
        return None, f"{type(err).__name__}: {err}"
    code = reply.status_code
    if code == 200:
        return (reply.text or "").strip() or None, None
    return None, localefmt.chu(f"VERSION chưa có trên nhánh main (HTTP {code})",
                               f"VERSION is not on the main branch yet (HTTP {code})")


async def _changelog_top(deps: AppUpdateDeps, newest, current):
    """Highest version the release list announces. Its cache is refreshed first when it is over
    a minute old and VERSION showed nothing newer, so "Kiểm tra lại" need not wait for it."""
    stale = time.monotonic() - (deps.remote_log().get("at") or 0) > 60
    fresh = stale and not deps.is_newer(newest, current)
    releases, _ = await deps.remote_releases(refresh=bool(fresh))
    versions = [item.get("version") for item in releases or [] if deps.version_key(item.get("version"))]
    return max(versions, key=deps.version_key, default=None)


async def latest_remote_version(cur: str = ""):
    """(newest version on the main branch, error or None): the higher of two sources.

    raw.githubusercontent.com caches a file for 5 minutes (max-age=300, a query string does not
    get around it). Right after a release VERSION may still be old while CHANGELOG.md is new, or
    the other way round; the page once said "you have the latest (v1.0.0)" above a list
    announcing v1.0.1, with no button. The changelog keeps its own 10-minute cache."""
    deps = _deps()
    newest, problem = await _version_on_main()
    with contextlib.suppress(Exception):
        top = await _changelog_top(deps, newest, cur)
        if top and (not newest or deps.is_newer(top, newest)):
            newest, problem = top, None
    return newest, problem


@app.get("/version")
async def version_info():
    # Drawing the version label is also when store packs are checked for newer versions (at most
    # every six hours, in the background). No timer does that; see pack_updates.
    try:
        import pack_updates

        asyncio.create_task(pack_updates.on_open())
    except Exception as err:  # noqa: BLE001
        print(f"[pack updates] {type(err).__name__}: {err}", file=sys.stderr)
    deps = _deps()
    current = deps.read_version()
    newest, problem = await deps.latest_remote_version(current)
    mode = deps.deploy_mode()
    # Docker updates in place only when Watchtower answers a real probe, otherwise the page shows
    # redeploy steps; native and windows pull with git. self_update_off names what is missing.
    missing = (await deps.watchtower_problem()) if mode == "docker" else ""
    by_git = mode in ("native", "windows")
    return dict(current=current, latest=newest, update_available=deps.is_newer(newest, current),
                mode=mode, platform=host_platform(),
                can_self_update=by_git or (mode == "docker" and not missing), error=problem,
                self_update_off=missing, previous_version=deps.read_state().get("previous_version"))


def _log_tail(lines: int = 50) -> str:
    """The last lines of update.log, "" when there is none or it cannot be read."""
    log = cfgmod.STATE_DIR / "update.log"
    with contextlib.suppress(Exception):
        if log.exists():
            return "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    return ""


@app.get("/update/status")
def update_status():
    """Update progress for the UI's polling: update_state.json plus the last ~50 lines of
    update.log. Both survive a restart, so the result is still reported once the server is back."""
    return {"state": _deps().read_state(), "log_tail": _log_tail()}


def _update_recent(started_at, window_s=900) -> bool:
    """Whether an unfinished update started inside the window (~15 minutes).

    Only an update that really runs blocks the button. A phase left over from an old attempt
    (docker keeps 'restarting' forever, a dead updater, a reboot) is stale and may be retried, and
    so is a missing or broken started_at, so the button can never get stuck."""
    try:
        began = dt.datetime.fromisoformat(started_at)
    except Exception:  # noqa: BLE001 - None, "" or garbage: treated as stale
        return False
    return (dt.datetime.now() - began).total_seconds() < window_s


# ---- Docker: Watchtower ---------------------------------------------------------------------

async def docker_image_published(version: str):
    """Whether `ghcr.io/<repo>:<version>` is on GHCR: True or False, None when that cannot be told.

    VERSION on main changes the moment a PR merges, the image is ready 2 to 5 minutes later. A
    click in between made Watchtower pull the old `latest`, change nothing, and leave the button
    on "Đang cập nhật rồi" for 15 minutes. The package is public, so the registry is asked
    anonymously; a network error gives None, so nobody is blocked by mistake."""
    repo = GITHUB_REPO.lower()
    if version:
        with contextlib.suppress(Exception):
            import httpx

            async with httpx.AsyncClient(timeout=8) as http:
                grant = await http.get(f"https://ghcr.io/token?scope=repository:{repo}:pull")
                bearer = grant.json().get("token")
                if bearer:
                    wanted = {"Authorization": f"Bearer {bearer}", "Accept": _ACCEPTED_MANIFESTS}
                    found = await http.head(f"https://ghcr.io/v2/{repo}/manifests/{version}",
                                            headers=wanted)
                    return {200: True, 404: False}.get(found.status_code)
    return None


async def watchtower_post(token: str):
    """POST Watchtower's /v1/update and give back (HTTP status, JSON body or None). Watchtower
    answers only once the run is over; when it replaces this very container, the process dies
    before any answer comes."""
    import httpx

    async with httpx.AsyncClient(timeout=180) as http:
        reply = await http.post("http://watchtower:8080/v1/update",
                                headers={"Authorization": "Bearer " + token})
    body = None
    with contextlib.suppress(Exception):
        body = reply.json()
    return reply.status_code, body


def _retry_later(vi: str, en: str) -> str:
    """A Watchtower outcome followed by the advice to try again, then Redeploy."""
    return localefmt.chu(vi + " Thử lại sau ít phút; vẫn lỗi thì Redeploy.",
                         en + " Try again in a few minutes; if it still fails, Redeploy.")


def watchtower_no_update_reason(status: int, body) -> str:
    """Watchtower answered and this container still runs, so nothing was replaced: the sentence
    to show the user, or "" when Watchtower reports an update (a new container is on its way)."""
    if status == 429:
        return localefmt.chu(
            "Watchtower đang bận một lần cập nhật khác. Chờ một phút rồi thử lại.",
            "Watchtower is busy with another update. Wait a minute and try again.")
    if status >= 400:
        return _retry_later(f"Watchtower báo lỗi (HTTP {status}).",
                            f"Watchtower reported an error (HTTP {status}).")
    summary = (body or {}).get("summary") if isinstance(body, dict) else None
    if not isinstance(summary, dict):
        summary = {}
    if summary.get("failed"):
        return _retry_later("Watchtower kéo hoặc khởi động bản mới bị lỗi.",
                            "Watchtower failed to pull or start the new version.")
    if summary.get("updated"):
        return ""  # a new container is coming; this one is about to stop
    return localefmt.chu(
        "Watchtower chưa thấy image mới để kéo (bản mới có thể chưa đóng gói xong). "
        "Thử lại sau ít phút.",
        "Watchtower found no new image to pull (the new version may still be building). "
        "Try again in a few minutes.")


async def watchtower_update(token: str, started_at: str):
    """Ask Watchtower for the update. When it answers without replacing this container, the
    "restarting" claim is released at once with the reason; it used to sit there for 15 minutes
    and every new click got "Đang cập nhật rồi, chờ chút"."""
    deps = _deps()
    try:
        status, body = await deps.watchtower_post(token)
    except Exception as err:  # noqa: BLE001
        # A cut connection usually means Watchtower is stopping this container to replace it.
        print(f"[update] watchtower trigger: {err}", file=sys.stderr)
        return
    reason = watchtower_no_update_reason(status, body)
    if reason:
        print(f"[update] watchtower trả lời mà không thay container (HTTP {status}, {body}): "
              f"{reason}", file=sys.stderr)
        claim = deps.read_state()
        if (claim.get("phase"), claim.get("started_at")) == ("restarting", started_at):
            deps.write_state(dict(phase="idle", result="error", error=reason, finished_at=_now_iso()))


def _release_update_claim() -> None:
    _deps().write_state({"phase": "idle"})


def _refusal(status_code: int, **body) -> JSONResponse:
    """The claim goes back to idle and the page gets the reason."""
    _release_update_claim()
    return JSONResponse(dict(ok=False, **body), status_code=status_code)


def _refuse_self_built_image(current, newest):
    image = f"{deploy_info.OFFICIAL_IMAGE}:latest"
    vi = ("Naota này chạy bằng image tự đóng gói, không phải image chính thức, nên kéo lại hay "
          "Redeploy vẫn ra đúng bản cũ. Đổi sang image chính thức một lần (dữ liệu, brain và "
          f"đăng nhập giữ nguyên): trong file compose, sửa dòng image: thành {image} rồi "
          "chạy lệnh dưới. Từ đó nút cập nhật dùng được. Tự build từ mã nguồn thì cập nhật bằng "
          "./update.sh. Hướng dẫn đầy đủ: DEPLOY.md, mục Cập nhật.")
    en = ("This Naota runs a self-built image, not the official one, so pulling or Redeploying "
          "brings back the same old version. Switch to the official image once (data, brains and "
          f"logins are kept): in the compose file, change the image: line to {image}, then run "
          "the command below. After that the Update button works. Building from source? Update "
          "with ./update.sh. Full steps: DEPLOY.md, Updating section.")
    return _refusal(400, self_built=True, current=current, latest=newest,
                    error=localefmt.chu(vi, en), manual=_REDEPLOY)


def _refuse_without_watchtower(current, newest, previous):
    vi = ("Bản Docker cập nhật bằng REDEPLOY để kéo image mới: trên Hostinger bấm Redeploy "
          "trong Docker Manager; trên VPS chạy lệnh dưới. Nếu bản mới lỗi, pin tag phiên bản cũ "
          "rồi Redeploy để lùi.")
    en = ("The Docker version updates by REDEPLOYING to pull the new image: on Hostinger "
          "click Redeploy in Docker Manager; on a VPS run the command below. If the new version "
          "breaks, pin the old version tag and Redeploy to roll back.")
    return _refusal(400, error=localefmt.chu(vi, en), manual=_REDEPLOY, current=current,
                    latest=newest, previous_version=previous)


def _refuse_image_not_built(current, newest):
    wait = localefmt.chu(
        f"Bản v{newest} vừa phát hành, image Docker còn đang đóng gói "
        "(thường 2 đến 5 phút sau khi phát hành). Thử lại sau ít phút.",
        f"v{newest} was just released and its Docker image is still building "
        "(usually 2 to 5 minutes after release). Try again in a few minutes.")
    return _refusal(409, retry=True, current=current, latest=newest, error=wait)


def _claim(phase: str, started_at: "str | None" = None, **fields) -> None:
    """Record a new update attempt in update_state.json."""
    _deps().write_state(dict(phase=phase, started_at=started_at or _now_iso(), finished_at=None,
                             **fields))


async def _update_docker(current, newest, previous):
    deps = _deps()
    # A user's VPS stuck on an old version: an image built on a PC and loaded onto a VPS lives in
    # no registry, so Redeploy, `--pull always` and Watchtower all bring back the same build.
    # Each refusal frees the "preparing" claim.
    if not deploy_info.image_source():
        return _refuse_self_built_image(current, newest)
    if not await deps.watchtower_reachable():
        return _refuse_without_watchtower(current, newest, previous)
    # Released on main, image not built yet: Watchtower would pull the old image and do nothing,
    # so ask the user to wait.
    released = bool(newest) and deps.is_newer(newest, current)
    if released and (await deps.docker_image_published(newest)) is False:
        return _refuse_image_not_built(current, newest)
    began = _now_iso()
    _claim("restarting", started_at=began, old_version=current, target_version=newest,
           old_sha=None, result=None, error=None, stashed=False)
    job = asyncio.create_task(deps.watchtower_update(os.getenv("WATCHTOWER_TOKEN", ""), began))
    UPDATE_TASKS.add(job)
    job.add_done_callback(UPDATE_TASKS.discard)
    note = localefmt.chu("Đang kéo image mới + khởi động lại (~20-40s).",
                         "Pulling the new image and restarting (~20-40s).")
    return {"ok": True, "mode": "docker", "message": note}


# ---- The button -----------------------------------------------------------------------------

@app.post("/update")
async def do_update():
    """Update to the newest version. A git checkout (windows/native) starts a DETACHED updater.py
    (stop, pull, pip, start, health check, rollback); Docker goes through Watchtower when it is
    there and otherwise explains how to redeploy."""
    return await _update_core()


async def _update_core():
    """Body of POST /update, shared with `naota_improve op=update` (route handlers are never
    called as plain functions, see test_handler_khong_goi_truc_tiep). A dict, or a JSONResponse
    when it refuses."""
    deps = _deps()
    state = deps.read_state()
    phase = state.get("phase")
    if phase in UPDATE_ACTIVE and _update_recent(state.get("started_at")):
        busy = localefmt.chu("Đang cập nhật rồi, chờ chút.", "An update is already running, please wait.")
        return JSONResponse({"ok": False, "error": busy, "phase": phase}, status_code=409)
    # Claimed right after the check, with no await between (atomic on the event loop), so a
    # double click reads "preparing", which is active, and gets 409.
    _claim("preparing", old_version=None, old_sha=None, target_version=None, result=None, error=None)
    mode, current = deps.deploy_mode(), deps.read_version()
    newest, _ = await deps.latest_remote_version(current)
    if mode != "docker":
        return deps.update_git_checkout(mode, current, newest)
    return await _update_docker(current, newest, state.get("previous_version"))


async def self_upgrade_start() -> dict:
    """`naota_improve op=update`: exactly the Update button's path, its answer as a dict."""
    outcome = await _update_core()
    if isinstance(outcome, dict):
        return outcome
    with contextlib.suppress(Exception):
        return json.loads(bytes(outcome.body).decode("utf-8"))
    return {"ok": False, "error": localefmt.chu("Cập nhật không bắt đầu được.", "The update did not start.")}


async def self_upgrade_versions() -> tuple:
    deps = _deps()
    current = deps.read_version()
    newest, _ = await deps.latest_remote_version(current)
    return current, newest


def register(server, deps: AppUpdateDeps) -> None:
    """Keep the deps and mount GET /version, GET /update/status and POST /update."""
    _wiring.deps = deps
    server.include_router(app)
