"""Models page back end: provider sign-ins, CLI updates, extra plan accounts and MCP servers.

Everything the Models and Connections pages ask about one engine lives here: the ChatGPT,
Claude Code, Grok Build and Antigravity cards (sign in, sign out, check, long-lived token),
the update buttons and the hourly update pass for each CLI, extra accounts on a plan card,
the Codex session log cleanup, the MCP server list, the connector catalog, the hub endpoint
and the Naota Gate brain picker. It also owns the first startup hooks of the whole app.

Helpers that stay in main.py arrive through `ModelSigninDeps`. Each one is wrapped in a
lambda over main's global name, so a test that replaces `main.<name>` reaches the code here
as well, and nothing defined further down main.py has to exist when this module loads.
"""

import asyncio
from contextlib import contextmanager, suppress
import os
import shlex
import sys
import time
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from fastapi import APIRouter, Body, Form, Query, Request
from starlette.responses import JSONResponse

import agy_update
import agy_warm
import antigravity_cli
import channel_accounts
import chatbot_store
import claude_auth
import claude_cli
import claude_setup_token
import claude_update
import cli_autoinstall
import cli_updates
import codex_update
import config as cfgmod
import connect_health
import core_off
import deploy_info
import grok_cli
import inbox
import localefmt
import mcp_catalog
import mcp_hub
import mcp_store
import model_routing
import npm_latest
import openai_oauth
import packs
import plan_accounts
import plugins_host
import sdk_update
import ssl_shared
import usage_store
import warm_pool
from claude_cli import (
    codex_mcp_native_add,
    codex_mcp_native_list,
    codex_mcp_native_remove,
    codex_mcp_native_status,
    codex_mcp_open_login_terminal,
    mcp_native_add,
    mcp_native_list,
    mcp_native_remove,
    mcp_native_status,
    mcp_open_auth_terminal,
)

router = APIRouter()


class ModelSigninDeps(NamedTuple):
    """What main.py lends this module. Read through `_main()` at call time, never at import."""

    # model routing and the provider cards
    providers_view: Callable[[dict], Any]
    plan_main_signed_in: Callable[[str], None]
    effective_main: Callable[[dict], dict]
    sync_legacy_engine: Callable[[dict], None]
    set_main_model: Callable[..., None]
    routing_main_fix: Callable[..., Any]
    routing_migrate: Callable[[dict], bool]
    provider_def: Callable[[str], Any]
    clear_pin_limit: Callable[..., bool]
    pin_limited: Callable[[], dict]
    # model lists and the cached CLI path
    models_cache: Callable[[], dict]
    provider_models_index: Callable[..., Any]
    health_cli: Callable[[], Any]
    # start-up chores
    migrate_reply_lang: Callable[[], Any]
    default_brain_dir: Callable[[], Any]
    usage_refresh_once: Callable[[], Any]
    # brains, the MCP hub and engine configs
    brain_root: Callable[..., str]
    apply_antigravity_hub: Callable[..., Any]
    apply_grok_hub: Callable[..., Any]
    hub_enabled: Callable[[], bool]
    strict_mcp: Callable[[], bool]
    after_mcp_change: Callable[..., None]
    direct_local_request: Callable[[Request], bool]
    # Claude Code helpers that tests swap on main
    run_claude_update: Callable[..., Any]
    probe_checks: Callable[[], tuple]
    auth_status: Callable[..., dict]
    login_ui_start: Callable[..., dict]
    login_ui_code: Callable[[str], dict]
    auth_logout: Callable[[], dict]
    find_claude_cli: Callable[[], Any]
    # two startup hooks that keep their old names in main.py
    claude_update_hook: Callable[[], Any]
    agy_update_hook: Callable[[], Any]


_wiring: dict = {}


def _main() -> ModelSigninDeps:
    return _wiring["deps"]


# --- Shared helpers ----------------------------------------------------------

def _log(line: str) -> None:
    print(line, file=sys.stderr)


def _log_failure(where: str, exc: BaseException) -> None:
    _log(f"{where}: {type(exc).__name__}: {exc}")


def _exc_text(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


# Every message this module shows, as (Vietnamese, English); `_say` picks the owner's language.
_TEXT = {
    "no_codex": ("Chưa thấy Codex CLI trên máy.", "Codex CLI was not found on this machine."),
    "no_extra_account": ("Thẻ này không thêm được tài khoản.",
                         "This card cannot hold another account."),
    "account_one_on_top": ("Tài khoản 1 đăng nhập ở phần trên của thẻ.",
                           "Account 1 signs in at the top of the card."),
    "no_folder": ("Không tạo được thư mục cho tài khoản.", "Could not create the account's folder."),
    "token_not_kept": ("Không lưu được token của tài khoản này.",
                       "Could not save this account's token."),
    "not_finished": ("Đăng nhập chưa xong.", "Sign-in not finished."),
    "not_started": ("Chưa bắt đầu đăng nhập.", "Sign-in has not started."),
    "no_provider": ("Không có nhà này", "No such provider"),
    "bad_token": ("Đây không phải token dài hạn của Claude. Token đúng bắt đầu bằng sk-ant-oat01-.",
                  "This is not a long-lived Claude token. A real one starts with sk-ant-oat01-."),
    "no_server_name": ("Thiếu tên server", "Missing server name"),
    "native_add_failed": ("native add lỗi", "native add failed"),
    "bad_data": ("Dữ liệu không hợp lệ", "Invalid data"),
}


def _say(key: str) -> str:
    vi, en = _TEXT[key]
    return localefmt.chu(vi, en)


def _ok(**fields) -> dict:
    """A success answer: `ok` first, then the given fields in order."""
    return {"ok": True, **fields}


def _refused(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": message}, status_code=status)


async def _json_body(request: Request):
    """The request body parsed as JSON; a broken body raises, as FastAPI would."""
    return await request.json()


async def _request_dict_lenient(request: Request) -> dict:
    """The request body as a dict; anything unreadable becomes {}."""
    try:
        return await request.json()
    except Exception:  # noqa: BLE001 - an empty or broken body reads as no fields
        return {}


def _engine_light_green(engine: str) -> None:
    """A confirmed sign-in turns the brain light green without waiting for the next probe."""
    connect_health.engine_reconnected(engine)


def _refresh_engines_light() -> None:
    """Probe the engines again so the brain light follows a change at once; never raises."""
    with suppress(Exception):
        connect_health.probe_engines()


@contextmanager
def _locked_settings():
    """Settings read under the settings lock; the caller decides whether to write them back."""
    lock = cfgmod._SETTINGS_LOCK
    with lock:
        yield cfgmod.read_settings()


def day_month_year(stamp) -> str:
    """A Unix time written as a local day/month/year."""
    return time.strftime("%d/%m/%Y", time.localtime(int(stamp or 0)))


def important_notice(text: str, dedup: str) -> None:
    """Ring the bell once with an important engine notice, folded together by `dedup`."""
    inbox.add(text, kind="system", source="engine", level="important", dedup=dedup)


# --- Provider cards and the ChatGPT sign-in ----------------------------------

@router.get("/providers")
async def providers_get():
    """Provider cards for the Models page."""
    return {"providers": _main().providers_view(cfgmod.read_settings())}


def _signin_step(step):
    """Run one ChatGPT sign-in step; an exception becomes a 400 carrying its text."""
    try:
        return step()
    except Exception as exc:  # noqa: BLE001 - shown on the card
        return JSONResponse({"error": _exc_text(exc)}, status_code=400)


def _codex_signed_in(result: dict) -> dict:
    """Once ChatGPT reports connected, the brain light goes green without waiting for a probe."""
    if result.get("status") == "connected":
        _engine_light_green("codex")
        _main().plan_main_signed_in("openai-oauth")
    return result


@router.post("/oauth/openai/start", name="oauth_openai_start")
def start_chatgpt_device_signin():
    return _signin_step(openai_oauth.start_device)


@router.post("/oauth/openai/poll")
def oauth_openai_poll():
    return _codex_signed_in(openai_oauth.poll())


@router.post("/oauth/openai/browser/start", name="oauth_openai_browser_start")
def start_chatgpt_browser_signin():
    return _signin_step(openai_oauth.start_browser)


@router.post("/oauth/openai/browser/finish")
async def oauth_openai_browser_finish(request: Request):
    body = await _request_dict_lenient(request) or {}
    pasted = body.get("callback") or body.get("url") or ""
    return _codex_signed_in(openai_oauth.finish_browser(pasted))


@router.post("/oauth/openai/disconnect", name="oauth_openai_disconnect")
def disconnect_chatgpt():
    host = _main()
    current = cfgmod.read_settings()
    model = current["model"]
    # Leaving the usage order hands the main seat to the next card, if this one held it.
    model_routing.drop_from_order(model, "openai-oauth")
    if host.effective_main(current).get("provider") == "openai-oauth":
        # Nothing else was connected, so Claude Code CLI becomes main again.
        host.set_main_model(current, "anthropic-cli", model.get("claude_model") or "opus")
    else:
        host.sync_legacy_engine(model)
    cfgmod.write_settings(current)
    openai_oauth.disconnect()
    # A warm app-server would go on with the login it was started with.
    warm_pool.POOL.drop_kind("codex")
    # Should that Claude Code be signed out as well, the next runnable card takes over.
    host.routing_main_fix()
    _refresh_engines_light()
    return _ok()


@router.get("/oauth/openai/status", name="oauth_openai_status")
def chatgpt_signin_status():
    return openai_oauth.status()  # device or browser flow, whichever ran last


# --- Claude Code card and the CLI update buttons -----------------------------

def _claude_cli_freshness(status: dict, refresh) -> None:
    """Installed CLI version, and whether it is too old to sign in (Connect Claude updates first)."""
    try:
        version = claude_update.cli_version(fresh=bool(refresh))
        status["cli_version"] = version
        status["cli_outdated"] = claude_update.older_than(version, claude_update.MIN_SIGNIN)
        status["cli_min"] = claude_update.MIN_SIGNIN
    except Exception as exc:  # noqa: BLE001
        _log_failure("[claude status] version", exc)


def _claude_connector_reach(status: dict) -> None:
    """Whether claude.ai connectors load: a token cannot carry them, a scoped full login can."""
    try:
        runs_on = claude_auth.runs_on()
        status["auth_runs_on"] = runs_on
        status["auth_connectors"] = runs_on == "login"
        status["auth_login_first"] = claude_auth.login_then_token()
    except Exception as exc:  # noqa: BLE001 - the card draws without these fields
        _log_failure("[claude status] connectors", exc)


def _claude_card_fields(status: dict, refresh) -> None:
    """Every extra field of the Claude Code card; all of them read a file or memory."""
    status.update(
        cap_nhat=claude_update.doc_trang_thai(),
        cap_nhat_docker=deploy_info.deploy_mode() == "docker",
        auto_update=claude_update.bat(),
        auto_update_env_off=claude_update.env_off(),
    )
    status["sdk"] = sdk_update.status()
    # Which credentials the turns use, and the dates (never the value) of a long-lived token.
    status["auth_mode"] = claude_auth.che_do()
    status["auth_token"] = claude_auth.token_info()
    # Windows has no pseudo-terminal, so `claude setup-token` cannot run from the card there.
    status["auth_token_auto"] = claude_setup_token.supported()
    if not status.get("cli_missing"):
        _claude_cli_freshness(status, refresh)
    _claude_connector_reach(status)


@router.get("/claude/status")
def claude_status(refresh: bool = False):
    """Claude Code sign-in state; `refresh=1` skips the remembered answer and asks the CLI.

    Only the card's "check again" button refreshes; drawing the page reads memory so opening
    the Models page does not spawn a Node process each time.
    """
    host = _main()
    answer = host.auth_status(bo_qua_cache=bool(refresh))
    if refresh and answer.get("connected"):
        # A confirmed sign-in turns off "no AI model connected" before the periodic probe.
        _engine_light_green("claude")
    # The fresh answer may move a signed-out main Claude Code aside, or give a signed-in one
    # its seat back.
    host.routing_main_fix()
    status = dict(answer)
    _claude_card_fields(status, refresh)
    return status


def _latest(info: dict) -> str:
    """The newest version npm reported for a CLI, or "" when it could not be read."""
    return info.get("latest") or ""


async def _update_codex(reason: str, target="") -> dict:
    """Update Codex in a worker, then read the ChatGPT plan's model list again.

    That list is what Codex itself reports (codex_models), so a newer build can bring models
    the card did not show, or a list where there was none at all.
    """
    host = _main()
    cache = host.models_cache()
    before = set((cache.get("openai-oauth") or {}).get("ids") or [])
    result = await asyncio.to_thread(codex_update.update, reason, target)
    if result.get("changed") or (result.get("ok") and not before):
        cache.pop("openai-oauth", None)
        try:
            now = (await host.provider_models_index("openai-oauth", refresh=True)).get("models") or []
        except Exception as exc:  # noqa: BLE001 - the update stands; the card reads again later
            _log_failure("[codex update] model list after the update", exc)
            now = []
        result["new_models"] = [m for m in now if m not in before] if before else []
        result["models"] = len(now)
    summary = f"[codex update] {result.get('from') or '?'} -> {result.get('to') or '?'} ({reason})"
    if result.get("error"):
        summary += f": {result.get('error')}"
    _log(summary)
    return result


class _PageOpenUpdates:
    """The update the Models page starts when it opens, one task per CLI.

    A second tab or a reload joins the running task instead of starting `npm install` on top
    of it.
    """

    def __init__(self) -> None:
        self.tasks: dict = {}

    def running(self, cli: str) -> bool:
        task = self.tasks.get(cli)
        return task is not None and not task.done()

    def start(self, cli: str, target: str) -> None:
        if self.running(cli):
            return
        if cli == "claude":
            work = _main().run_claude_update("page_open", target)
        else:
            work = _update_codex("page_open", target)
        self.tasks[cli] = asyncio.create_task(work)

    async def join(self, cli: str):
        return await asyncio.shield(self.tasks[cli])


_page_updates = _PageOpenUpdates()


async def _cli_info(cli: str, reader, fresh: bool) -> dict:
    try:
        return await asyncio.to_thread(reader, fresh)
    except Exception as exc:  # noqa: BLE001 - one unreadable CLI must not hide the other one
        _log_failure(f"[cli updates] {cli}", exc)
        return {"found": False}


@router.get("/cli/updates", name="cli_updates_status")
async def cli_update_report(auto: bool = Query(False), fresh: bool = Query(False)):
    """Installed and newest versions of Claude Code and Codex, with the switch and last attempt.

    `auto=1` (sent when the page opens) also starts the update of a CLI whose switch is on
    and that has a newer npm release (cli_updates.auto_due); the answer then says `running`
    and the page polls until it is done. `fresh=1` asks npm again instead of using the
    ten-minute memory.
    """
    report = {}
    for cli, reader in (("claude", cli_updates.claude_info), ("codex", cli_updates.codex_info)):
        info = await _cli_info(cli, reader, fresh)
        due = cli_updates.auto_due(info, info.get("last") or {})
        if auto and due and not _page_updates.running(cli):
            _page_updates.start(cli, _latest(info))
        info["running"] = _page_updates.running(cli)
        report[cli] = info
    return report


async def _codex_from_npm() -> dict:
    """What npm says about Codex right now (installed, newest, newer), skipping the memory."""
    return await asyncio.to_thread(cli_updates.codex_info, True)


@router.post("/codex/update", name="codex_update_now")
async def update_codex_from_card():
    """Update button on the ChatGPT card: update Codex now, then reread the model list."""
    info = await _codex_from_npm()
    if not info.get("found"):
        return {"ok": False, "error": _say("no_codex")}
    if _page_updates.running("codex"):
        # The update the page started on opening is already busy; its answer is this one.
        return await _page_updates.join("codex")
    return await _update_codex("manual", _latest(info))


@router.post("/claude/update", name="claude_update_now")
async def update_claude_from_card():
    """"Update Claude Code" button on the Models page: run now instead of waiting for the day.

    The same press also checks for a newer Claude Agent SDK; that result rides along under
    `sdk` and never decides whether the Claude Code update itself succeeded.
    """
    if _page_updates.running("claude"):
        result = await _page_updates.join("claude")
    else:
        latest = await asyncio.to_thread(npm_latest.latest, claude_update.NPM_PACKAGE)
        result = await _main().run_claude_update("tay", latest)
    reply = dict(result or {})
    reply["sdk"] = await _try_sdk_update("manual")
    return reply


_SDK_STATUS_KEYS = ("installed", "loaded", "restart_needed")


async def _try_sdk_update(reason: str) -> dict:
    """One attempt at updating the Claude Agent SDK, in a worker (pip plus a check: minutes)."""
    try:
        result = await asyncio.to_thread(sdk_update.update, reason)
    except Exception as exc:  # noqa: BLE001 - reported to the page, never a failed request
        result = {"ok": False, "error": _exc_text(exc)}
    if result.get("changed"):
        _log(f"[sdk update] claude-agent-sdk {result.get('from')} -> {result.get('to')} "
             f"({reason}); in use after the next restart")
    elif not (result.get("ok") or result.get("docker")):
        _log(f"[sdk update] not updated ({reason}): {result.get('error')}")
    status = sdk_update.status()
    return {**result, **{key: value for key, value in status.items() if key in _SDK_STATUS_KEYS}}


# --- Startup hooks: the first of the app, attached by register in order ------

async def _widen_io_pool():
    """Swap in a bigger default thread pool for `asyncio.to_thread` / `io_offload.run_io`.

    Python's own pool holds min(32, CPUs + 4) threads, five or six on a small VPS, shared by
    team reads, the team scheduler, agent turns and page reads, so one busy agent could keep
    a click waiting for a thread. The work is SQLite and files, so threads are cheap. It has
    to remain the very first startup hook.
    """
    from concurrent.futures import ThreadPoolExecutor
    workers = max(32, 4 * (os.cpu_count() or 1))
    try:
        executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="naota-io")
        asyncio.get_running_loop().set_default_executor(executor)
    except Exception as exc:  # noqa: BLE001 - the stock pool still works, only smaller
        _log_failure("[io pool] kept the default pool", exc)


def migrate_reply_lang_to_profile():
    """main.py's migration, looked up when the hook runs (a test may have replaced it)."""
    return _main().migrate_reply_lang()


async def _reply_lang_to_profile():
    """A reply language still pinned in Settings moves into the profile on every start."""
    await asyncio.to_thread(migrate_reply_lang_to_profile)


def _kept_value_readers() -> tuple:
    """Each kept value (kept.py) the event loop needs from the very first request."""
    host = _main()
    return (
        cfgmod.read_settings,
        host.default_brain_dir,
        packs.signature,
        mcp_catalog.load,
        mcp_hub.hub_token,
        mcp_hub._store_mtime,
        lambda: plugins_host.shared_signature(),
        channel_accounts._load,
        chatbot_store._load,
        host.health_cli().get,
    )


async def _prime_kept_values():
    """Fill the kept values in a worker before any request has to wait for them.

    Without this the first request after a restart reads every one of them on the event
    loop, just when the disk is slowest after an update. The start waits ten seconds at
    most; a slower disk finishes the reads in the background.
    """
    def warm_all():
        for reader in _kept_value_readers():
            try:
                reader()
            except Exception as exc:  # noqa: BLE001 - its first caller reads it instead
                _log_failure("[kept] prime", exc)

    try:
        await asyncio.wait_for(asyncio.to_thread(warm_all), timeout=10)
    except Exception as exc:  # noqa: BLE001 - the thread goes on, the server starts anyway
        _log(f"[kept] prime not finished at start-up: {type(exc).__name__}")


async def _warm_shared_ssl():
    """The shared SSL context (ssl_shared.py) loads its certificates in a worker, off the loop."""
    await asyncio.to_thread(ssl_shared.warm)


async def _usage_ledger_compact_on_start():
    """Strip usage.json of the Team replay snapshots earlier builds kept there.

    A busy Team left tens of thousands, and each model call read and wrote the whole file on
    the event loop. This runs in a worker before the first turn opens the ledger.
    """
    try:
        snapshots = await asyncio.to_thread(usage_store.compact)
    except Exception as exc:  # noqa: BLE001 - the first record() cleans up the same way
        _log_failure("[usage] compact failed", exc)
        return
    if snapshots:
        _log(f"[usage] usage.json: removed {snapshots} team snapshots kept by an earlier version")


def _migrate_routing_settings() -> None:
    host = _main()
    with _locked_settings() as settings:
        migrated = host.routing_migrate(settings)
        lifted = model_routing.raise_default_reasoning(settings.setdefault("model", {}))
        if migrated or lifted:
            cfgmod.write_settings(settings)
        if migrated:
            _log("[routing] settings moved to the usage order")
        if lifted:
            _log(f"[routing] default reasoning raised to {model_routing.DEFAULT_LEVEL} once")
    # Only a remembered CLI answer is used here; the health round asks the CLI later.
    host.routing_main_fix()


async def _routing_migrate_on_start():
    """One-time move of the settings to the usage-order layout (model-routing spec, part 4)."""
    try:
        await asyncio.to_thread(_migrate_routing_settings)
    except Exception as exc:  # noqa: BLE001 - routing reads the old fields until the next start
        _log_failure("[routing] migration failed", exc)


# --- The hourly CLI update passes --------------------------------------------

async def _daily_claude_pass(in_docker: bool) -> None:
    if in_docker or not claude_update.bat():
        return
    if claude_update.den_han() and claude_cli.find_claude_cli():
        await _main().run_claude_update("tu_dong")


async def _daily_codex_pass() -> None:
    """Codex is updated only when npm really has something newer."""
    if not (codex_update.enabled() and codex_update.due() and claude_cli.find_codex_cli()):
        return
    info = await _codex_from_npm()
    if info.get("newer") and not _page_updates.running("codex"):
        await _update_codex("auto", _latest(info))
    elif _latest(info):
        # Already current: remember the look, so the next one is tomorrow rather than in an hour.
        codex_update.mark_checked()


async def _daily_sdk_pass(in_docker: bool) -> None:
    if not in_docker and sdk_update.enabled() and sdk_update.due():
        await _try_sdk_update("auto")


async def _every_hour_after(first_wait: int, steps) -> None:
    """Run each (label, step) pair once an hour, the first round after `first_wait` seconds."""
    await asyncio.sleep(first_wait)
    while True:
        for label, step in steps:
            try:
                await step()
            except Exception as exc:  # noqa: BLE001 - one CLI never holds up the others
                _log_failure(label, exc)
        await asyncio.sleep(60 * 60)


def start_hourly_cli_updates() -> None:
    """Start the hourly pass that runs every CLI update that is due (once a day each).

    A machine that only uses Claude through Naota would otherwise keep an old CLI, and new
    models would never reach the picker. The first round comes two minutes after start-up.
    Every round reads the on/off switches again, so the Models page toggle needs no restart.
    Inside Docker the image ships Claude Code and the SDK, so only Codex updates (into
    ~/.local).
    """
    in_docker = deploy_info.deploy_mode() == "docker"
    steps = (
        ("[claude update] vòng tự cập nhật lỗi", lambda: _daily_claude_pass(in_docker)),
        ("[codex update] daily pass failed", _daily_codex_pass),
        ("[sdk update] daily pass failed", lambda: _daily_sdk_pass(in_docker)),
    )
    asyncio.create_task(_every_hour_after(120, steps))


# --- Antigravity and Grok cards, Codex session logs --------------------------

@router.get("/antigravity/status", name="antigravity_status")
def antigravity_card():
    """Antigravity CLI card on the Models page."""
    status = antigravity_cli.auth_status()
    status.update(
        cli_path=antigravity_cli.find_antigravity_cli() or "",
        cai_lenh=antigravity_cli.lenh_cai(),
        tu_cai=cli_autoinstall.state("agy"),
        huong_dan=antigravity_cli.login_huong_dan(),
        cap_nhat=agy_update.doc_trang_thai(),
    )
    return status


async def _update_agy(reason: str) -> dict:
    """`agy update` in a worker; a new build forgets the cached model list so new models appear."""
    result = await asyncio.to_thread(agy_update.cap_nhat, reason)
    if result.get("doi"):
        _main().models_cache().pop("antigravity-cli", None)
        _log(f"[agy update] {result.get('truoc')} -> {result.get('sau')} ({reason})")
    elif not result.get("ok"):
        _log(f"[agy update] không cập nhật được ({reason}): {result.get('error')}")
    return result


async def _agy_pass() -> None:
    if agy_update.den_han() and antigravity_cli.find_antigravity_cli():
        await _update_agy("tu_dong")


def start_hourly_agy_update() -> None:
    """Hourly `agy update` once it is due (every 24 hours), in Docker as well.

    A container installs `agy` once into the user folder on the data disk, so without this it
    would keep its install version forever. The first round is three minutes after boot, a
    minute behind the Claude pass.
    """
    if agy_update.bat():
        steps = (("[agy update] vòng tự cập nhật lỗi", _agy_pass),)
        asyncio.create_task(_every_hour_after(180, steps))


# The daily cleanup task is kept here; an unreferenced task may be collected mid-run.
_codex_log_jobs = set()


def _janitor():
    """codex_log_janitor, imported only when the cleanup is first needed."""
    import codex_log_janitor
    return codex_log_janitor


async def _sweep_codex_logs_once(dry_run=False) -> dict:
    """One pass over the Codex session logs.

    The token statistics are read from those very logs, so they are brought up to date
    first; if that fails the pass is skipped rather than losing a day of numbers.
    """
    if not dry_run and not await _main().usage_refresh_once():
        return {
            "skipped": "usage statistics could not be refreshed",
            "removed": 0,
            "freed": 0,
        }
    return await asyncio.to_thread(_janitor().sweep, dry_run=dry_run)


async def _sweep_codex_logs_daily(janitor) -> None:
    await asyncio.sleep(7 * 60)
    while True:
        try:
            if janitor.enabled():
                await _sweep_codex_logs_once()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            _log_failure("[codex logs] loop", exc)
        await asyncio.sleep(janitor.INTERVAL_SECONDS)


async def _codex_log_janitor_start():
    """Daily Codex log cleanup: files past 7 days go, and every account stays under 3 GB.

    Tuned with NAOTA_CODEX_LOG_DAYS and NAOTA_CODEX_LOG_MAX_GB; NAOTA_CODEX_LOG_CLEANUP=0
    switches it off. The first pass is seven minutes after start-up, after the worktree
    cleanup.
    """
    _codex_log_jobs.add(asyncio.create_task(_sweep_codex_logs_daily(_janitor())))


@router.get("/codex/logs", name="codex_logs_status")
async def codex_log_sizes():
    """Codex session log size per ChatGPT account, plus the last cleanup report."""
    janitor = _janitor()
    usage = await asyncio.to_thread(janitor.usage)
    return _ok(usage=usage, last=janitor.last_report())


@router.post("/codex/logs/clean", name="codex_logs_clean")
async def clean_codex_logs(payload: dict = Body(None)):
    """Run the Codex log cleanup now; `dry_run` only lists what would be removed."""
    dry_run = bool((payload or {}).get("dry_run"))
    return _ok(report=await _sweep_codex_logs_once(dry_run=dry_run))


def _rewrite_hub_config(engine: str, apply, root: str) -> None:
    """Write the engine's MCP config for this brain again; a failure is only logged."""
    try:
        apply(types.SimpleNamespace(cwd=root), root)
    except Exception as exc:  # noqa: BLE001 - the check below reports what landed
        _log(f"[{engine} check] ghi cấu hình MCP: {exc}")


def _hub_state(read_state, root: str, broken: dict) -> dict:
    """The engine's own view of its MCP config, plus whether Naota's hub is switched on."""
    try:
        state = read_state(root)
        state["hub_bat"] = _main().hub_enabled()
        return state
    except Exception as exc:  # noqa: BLE001 - the report carries the error instead
        return {**broken, "loi": _exc_text(exc)}


@router.post("/antigravity/check", name="antigravity_check")
async def check_antigravity(brain: str = "brain"):
    """Run one real turn and confirm the MCP hub landed in `agy`'s configuration.

    The remembered `agy models` answer only proves the account is alive, not that chat works,
    so this button runs a real turn. The `mcp` part rewrites the config and reads that same
    file back: a config written to the wrong place or under the wrong key leaves `agy`
    running smoothly with no Naota tools and no error anywhere.
    """
    host = _main()
    root = host.brain_root(brain)
    _rewrite_hub_config("antigravity", host.apply_antigravity_hub, root)
    report = await asyncio.to_thread(antigravity_cli.kiem_tra_nhanh)
    report["mcp"] = _hub_state(antigravity_cli.trang_thai_mcp, root,
                               {"ok": False, "files": [], "thieu": []})
    return report


def _grok_diagnosis() -> dict:
    """File and key names of the Grok sign-in, never their values (those log in to xAI)."""
    try:
        return grok_cli.chan_doan()
    except Exception as exc:  # noqa: BLE001 - the card shows the error in place of the block
        return {"loi": _exc_text(exc)}


@router.get("/grok/status", name="grok_status")
def grok_card():
    """Grok Build card on the Models page, with a diagnosis block.

    The diagnosis lists file and key names only, never values: the values in
    `~/.grok/auth.json` are what signs in to the user's xAI account.
    """
    status = grok_cli.auth_status()
    status.update(
        cli_path=grok_cli.find_grok_cli() or "",
        cai_lenh=grok_cli.lenh_cai(),
        tu_cai=cli_autoinstall.state("grok"),
        huong_dan=grok_cli.login_huong_dan(),
    )
    status["chan_doan"] = _grok_diagnosis()
    return status


# --- Extra accounts on a plan card (plan_accounts) ---------------------------
# Account 1 uses the card's own buttons. Every extra account signs in into a folder of its
# own: ChatGPT through Naota's device code flow, Grok through `grok login --device-auth`,
# Claude Code through `claude setup-token` (a link, then a pasted code, stored as a
# long-lived token). One sign-in at a time, keyed by account id.
_PLAN_LOGIN: dict[str, dict] = {}


def _finish_plan_login(provider, account_id) -> dict:
    """Finish an extra account's sign-in and add it to the card's list of accounts."""
    started = _PLAN_LOGIN.pop(account_id, None) or {}
    plan_accounts.mark_signed_in(provider, plan_accounts.home(provider, account_id))
    with _locked_settings() as settings:
        plan_accounts.add(settings["model"], provider, account_id, started.get("label", ""))
        model_routing.clear_rest(provider, account_id)
        cfgmod.write_settings(settings)
    return _ok(connected=True, account_id=account_id)


def _claude_login_file(folder):
    """Extra Claude accounts keep a token file; an older login left .credentials.json."""
    names = (plan_accounts._CLAUDE_TOKEN, ".credentials.json")
    return next((Path(folder) / n for n in names if (Path(folder) / n).exists()), None)


_LOGIN_FILE_READERS = {
    "grok": lambda folder: grok_cli._doc_phien(folder)[0],
    "agy": lambda folder: plan_accounts.agy_token_file(folder),
}


def _plan_login_fresh(provider: str, account_id: str, folder: Path | None) -> bool:
    """True only for a login file written after this sign-in began.

    "Sign in again" keeps the old, expired file where it was, and seeing it must not end the
    new sign-in on the spot.
    """
    began = float((_PLAN_LOGIN.get(account_id) or {}).get("ts") or 0)
    try:
        reader = _LOGIN_FILE_READERS.get(plan_accounts.KIND[provider])
        if reader is not None:
            found = reader(folder)
        else:
            found = _claude_login_file(folder)
            if found is None:
                # On macOS Claude keeps its credentials in the Keychain: no file to look at.
                return sys.platform == "darwin"
        return bool(found) and Path(found).stat().st_mtime >= began - 2
    except Exception:  # noqa: BLE001 - an unreadable file means the sign-in is not done
        return False


class _Signin:
    """One extra account being signed in: which card, which account, which folder."""

    def __init__(self, provider: str, account_id: str):
        self.provider = provider
        self.account_id = account_id
        self.folder = plan_accounts.home(provider, account_id)

    def fresh(self) -> bool:
        return _plan_login_fresh(self.provider, self.account_id, self.folder)

    def finish(self) -> dict:
        return _finish_plan_login(self.provider, self.account_id)

    def link(self, url: str, code: str, needs_code: bool = False) -> dict:
        return {"ok": True, "account_id": self.account_id, "url": url, "code": code,
                "needs_code": needs_code}

    def env(self) -> dict:
        return plan_accounts.env_for(self.provider, self.folder)


def _agy_terminal_command(signin: _Signin) -> str:
    """Command line that starts `agy` with the extra account's HOME and storage."""
    program = antigravity_cli.find_antigravity_cli() or "agy"
    prefix = " ".join(f"{key}={shlex.quote(value)}" for key, value in signin.env().items())
    return f"{prefix} {shlex.quote(program)}"


async def _start_agy_extra(signin: _Signin, ready: dict) -> dict:
    # agy signs in on a keyboard screen, so the page gets a command to paste into Naota's
    # Terminal page, which runs as the same user as Naota.
    return {**signin.link("", ""), "terminal": _agy_terminal_command(signin)}


async def _start_codex_extra(signin: _Signin, ready: dict) -> dict:
    try:
        device = await asyncio.to_thread(openai_oauth.start_device_for, signin.account_id)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
    return signin.link(device.get("verification_uri", ""), device.get("user_code", ""))


async def _start_grok_extra(signin: _Signin, ready: dict) -> dict:
    flow = await asyncio.to_thread(grok_cli.login_start, 30.0, signin.folder)
    if not flow.get("ok"):
        return flow
    if flow.get("xong") and signin.fresh():
        return signin.finish()
    return signin.link(flow.get("url", ""), flow.get("code", ""))


async def _start_claude_extra(signin: _Signin, ready: dict) -> dict:
    """An extra Claude Code account signs in like account 1, with a long-lived token.

    `claude setup-token` runs with the account's own folder, so the account never signs out
    halfway. Where the command cannot run (no pseudo-terminal on Windows) `claude auth login`
    into that folder is used instead.
    """
    host = _main()
    token_flow = claude_setup_token.supported()
    if token_flow:
        began = await asyncio.to_thread(claude_setup_token.start, host.find_claude_cli(),
                                        signin.env())
    else:
        _PLAN_LOGIN[signin.account_id]["via"] = "login"
        began = await asyncio.to_thread(host.login_ui_start, signin.env())
    if not began.get("ok"):
        _PLAN_LOGIN.pop(signin.account_id, None)
        return began
    return _claude_signin_started(signin.link(began.get("url", ""), "", needs_code=True), ready)


_EXTRA_STARTERS = {"agy": _start_agy_extra, "codex": _start_codex_extra,
                   "grok": _start_grok_extra}


def _plan_error(vi: str, en: str, status: int) -> JSONResponse:
    """A localized `{ok: false}` answer with an HTTP error status."""
    return JSONResponse({"ok": False, "error": localefmt.chu(vi, en)}, status)


@router.post("/plan-accounts/login-start", name="plan_account_login_start")
async def start_extra_account_signin(request: Request):
    """Begin an extra account's sign-in. Body {provider, label, account_id?}; an id re-signs it."""
    body = await _request_dict_lenient(request)
    provider = str(body.get("provider") or "")
    if not plan_accounts.supported(provider):
        return _plan_error(*_TEXT["no_extra_account"], 400)
    account_id = str(body.get("account_id") or "") or model_routing.new_account_id()
    if account_id == plan_accounts.MAIN:
        return _plan_error(*_TEXT["account_one_on_top"], 400)
    kind = plan_accounts.KIND[provider]
    ready = {}
    if kind == "claude":
        # Asked before any folder exists, so a sign-in held up by `claude update` (the page
        # keeps asking) leaves nothing on disk. Strict when `claude auth login` will run.
        strict = not claude_setup_token.supported()
        ready = await asyncio.to_thread(_claude_signin_ready, strict)
        if not ready.get("ok", False):
            return ready
    signin = _Signin(provider, account_id)
    if not signin.folder:
        return _plan_error(*_TEXT["no_folder"], 500)
    plan_accounts.prepare(provider, signin.folder)
    _PLAN_LOGIN[account_id] = {"provider": provider, "label": str(body.get("label") or "")[:60],
                               "ts": time.time()}
    starter = _EXTRA_STARTERS.get(kind, _start_claude_extra)
    return await starter(signin, ready)


def _extra_claude_uses_login(account_id: str) -> bool:
    """This extra Claude account signs in with `claude auth login` rather than `setup-token`."""
    return (_PLAN_LOGIN.get(account_id) or {}).get("via") == "login"


def _plan_claude_token_done(provider: str, account_id: str, token: str) -> dict:
    """Keep the token `setup-token` printed for an extra Claude account, then finish its sign-in."""
    account_home = plan_accounts.home(provider, account_id)
    kept = (claude_auth.valid_token(token)
            and plan_accounts.save_claude_token(account_home, claude_auth.clean_token(token)))
    if not kept:
        return {"ok": False, "error": _say("token_not_kept")}
    claude_setup_token.stop()
    # A warm `claude` process would keep the credentials it started with.
    warm_pool.POOL.drop_kind("claude")
    return _finish_plan_login(provider, account_id)


def _not_signed_in_yet(detail: dict) -> dict:
    return {"ok": False, "error": detail.get("error") or _say("not_finished")}


@router.post("/plan-accounts/login-code", name="plan_account_login_code")
async def send_extra_account_code(request: Request):
    """Claude Code only: the code shown after signing in on the web. Body {provider, account_id, code}."""
    body = await _request_dict_lenient(request)
    provider = str(body.get("provider") or "")
    account_id = str(body.get("account_id") or "")
    if provider != "anthropic-cli" or account_id not in _PLAN_LOGIN:
        return {"ok": False, "error": _say("not_started")}
    code = str(body.get("code") or "")
    if _extra_claude_uses_login(account_id):
        sent = await asyncio.to_thread(_main().login_ui_code, code)
        if sent.get("ok") and _plan_login_fresh(provider, account_id,
                                                plan_accounts.home(provider, account_id)):
            return _finish_plan_login(provider, account_id)
        return _not_signed_in_yet(sent)
    sent = await asyncio.to_thread(claude_setup_token.send_code, code)
    if not sent.get("ok"):
        return _not_signed_in_yet(sent)
    token = claude_setup_token.take_token() or sent.get("token") or ""
    return _plan_claude_token_done(provider, account_id, token)


async def _poll_claude_extra(signin: _Signin) -> dict:
    """Polling an extra Claude account; with a browser on this machine no code is needed."""
    if _extra_claude_uses_login(signin.account_id):
        state = await asyncio.to_thread(claude_cli.auth_login_ui_poll)
        if state.get("connected") and signin.fresh():
            return signin.finish()
    else:
        state = await asyncio.to_thread(claude_setup_token.poll)
        if state.get("token"):
            token = claude_setup_token.take_token() or state["token"]
            return _plan_claude_token_done(signin.provider, signin.account_id, token)
    if state.get("ended"):
        return {"ok": False, "connected": False, "error": state.get("error", "")}
    return _ok(connected=False)


async def _poll_codex_extra(signin: _Signin) -> dict:
    state = await asyncio.to_thread(openai_oauth.poll_for, signin.account_id, signin.folder)
    if state.get("status") == "connected":
        return signin.finish()
    return {"ok": state.get("status") != "error", "connected": False,
            "error": state.get("error", "")}


async def _poll_grok_extra(signin: _Signin) -> dict:
    state = await asyncio.to_thread(grok_cli.login_trang_thai, signin.folder)
    if state.get("connected") and signin.fresh():
        return signin.finish()
    # Grok always answers with `error`; it stays empty while the flow is still waiting.
    waiting = state.get("dang_cho")
    return _ok(connected=False, error="" if waiting else state.get("error", ""))


async def _poll_agy_extra(signin: _Signin) -> dict:
    if plan_accounts.agy_token_file(signin.folder) and signin.fresh():
        return signin.finish()
    return _ok(connected=False)


_EXTRA_POLLERS = {"codex": _poll_codex_extra, "grok": _poll_grok_extra, "agy": _poll_agy_extra}


@router.get("/plan-accounts/login-poll", name="plan_account_login_poll")
async def poll_extra_account_signin(provider: str = "", account_id: str = ""):
    """Has the extra account finished signing in? ChatGPT and Grok finish on the web without a code."""
    if account_id not in _PLAN_LOGIN or not plan_accounts.supported(provider):
        return {"ok": False, "connected": False, "error": _say("not_started")}
    signin = _Signin(provider, account_id)
    poller = _EXTRA_POLLERS.get(plan_accounts.KIND[provider], _poll_claude_extra)
    return await poller(signin)


def _stop_claude_login_process() -> None:
    """End a `claude auth login` child that is still running, if there is one."""
    try:
        child = claude_cli._LOGIN.get("proc")
        if child and child.poll() is None:
            claude_cli._kill_tree(child)
    except Exception:  # noqa: BLE001 - the child is gone or was never started
        return


def _cancel_claude_extra() -> None:
    claude_setup_token.stop()
    _stop_claude_login_process()


# What ends a half-finished extra sign-in, by kind of CLI (ChatGPT and agy leave nothing running).
_SIGNIN_CANCELS = {
    "grok": lambda: grok_cli.logout_huy_tien_trinh(),
    "claude": _cancel_claude_extra,
}


@router.post("/plan-accounts/login-cancel", name="plan_account_login_cancel")
async def cancel_extra_account_signin(request: Request):
    """Abort an unfinished sign-in; the empty folder of a never-finished account goes too."""
    body = await _request_dict_lenient(request)
    provider = str(body.get("provider") or "")
    account_id = str(body.get("account_id") or "")
    if not _PLAN_LOGIN.pop(account_id, None) or not plan_accounts.supported(provider):
        return _ok()
    model = cfgmod.read_settings().get("model") or {}
    if account_id not in {acc["id"] for acc in plan_accounts.accounts(model, provider)}:
        plan_accounts.remove_folder(provider, account_id)
    cancel = _SIGNIN_CANCELS.get(plan_accounts.KIND[provider])
    if cancel is not None:
        cancel()
    return _ok()


# --- Grok and Antigravity: sign-in, sign-out, out-of-quota mark --------------
# Raised by login-start so that only a sign-in begun here, and not a page that merely polls,
# clears the out-of-quota mark.
_grok_signin = {"pending": False}


@router.post("/grok/login-start")
async def grok_login_start():
    """Step 1: open the device-code flow and return the link and code for the user.

    There is no matching code step: `grok login --device-auth` keeps asking the server until
    the user finishes on the web, so the page simply polls `/grok/login-poll`.
    """
    _grok_signin["pending"] = True
    flow = await asyncio.to_thread(grok_cli.login_start)
    return flow


@router.get("/grok/login-poll")
def grok_login_poll():
    """Step 2: how far the sign-in has got; the page repeats this after login-start."""
    state = grok_cli.login_trang_thai()
    if _grok_signin["pending"] and state.get("connected"):
        _grok_signin["pending"] = False
        _main().plan_main_signed_in("grok-cli")
    return state


def _grok_leaves_order() -> None:
    """Take Grok out of the usage order; if it was main, the next card takes the seat."""
    with _locked_settings() as settings:
        model = settings["model"]
        if "grok-cli" in model_routing.stored_order(model):
            model_routing.drop_from_order(model, "grok-cli")
            _main().sync_legacy_engine(model)
            cfgmod.write_settings(settings)


@router.post("/grok/logout", name="grok_logout")
async def sign_grok_out():
    """Sign the xAI account out of this machine with `grok logout`.

    Unlike `agy`, whose token sits in the keyring out of reach, Grok has its own sign-out
    command, so this button does what it says.
    """
    result = await asyncio.to_thread(grok_cli.logout)
    try:
        await asyncio.to_thread(_grok_leaves_order)
    except Exception as exc:  # noqa: BLE001 - the sign-out has already happened
        _log_failure("[routing] grok logout", exc)
    return result


def _take_card_out(provider: str) -> None:
    """A disconnected card leaves the usage order; main moves on, or to Claude Code if it was alone."""
    host = _main()
    with _locked_settings() as settings:
        model = settings["model"]
        model_routing.drop_from_order(model, provider)
        if host.effective_main(settings).get("provider") == provider:
            host.set_main_model(settings, "anthropic-cli", model.get("claude_model") or "opus")
        else:
            host.sync_legacy_engine(model)
        cfgmod.write_settings(settings)


def _forget_agy_session() -> None:
    """Forget what was known about the Antigravity sign-in and its model list."""
    antigravity_cli.forget_status()
    # A warm agy process would keep the sign-in it started with.
    warm_pool.POOL.drop_kind(agy_warm.KIND)
    _main().models_cache().pop("antigravity-cli", None)


def _set_agy_card_off(off: bool) -> None:
    cfgmod.update_settings({"model": {antigravity_cli._OFF_KEY: off}})


def _switch_agy_card_off() -> None:
    _take_card_out("antigravity-cli")
    _set_agy_card_off(True)


@router.post("/antigravity/logout")
async def antigravity_logout():
    """Disconnect the Antigravity card.

    The Google session lives in the OS keyring, beyond Naota's reach, so this runs the CLI's
    own sign-out when the binary has one, and always switches the card off in Naota so no
    chat, background job or fallback uses it until the owner taps "Connect again".
    """
    result = await asyncio.to_thread(antigravity_cli.logout)
    try:
        await asyncio.to_thread(_switch_agy_card_off)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": _exc_text(exc)}
    _forget_agy_session()
    _main().pin_limited().pop("antigravity-cli", None)
    _refresh_engines_light()
    return _ok(cli_logout=bool(result.get("cli_logout")), error=result.get("error", ""))


@router.post("/antigravity/reconnect")
async def antigravity_reconnect():
    """Switch the Antigravity card back on and ask `agy` afresh whether it is signed in."""
    await asyncio.to_thread(_set_agy_card_off, False)
    _forget_agy_session()
    state = await asyncio.to_thread(antigravity_cli.auth_status, True)
    return _ok(connected=bool(state.get("connected")), error=state.get("error", ""))


@router.post("/routing/retry", name="routing_retry")
async def retry_card_now(provider: str = Form(...)):
    """"Use again now" on a card shown as out of quota: clear the mark so the next turn tries it."""
    host = _main()
    if not host.provider_def(provider):
        return _refused(_say("no_provider"))
    lifted = await asyncio.to_thread(host.clear_pin_limit, provider)
    return _ok(lifted=lifted)


@router.post("/grok/check", name="grok_check")
async def check_grok(brain: str = "brain"):
    """Run one real turn and confirm the MCP hub landed in `grok`'s configuration.

    A present `auth.json` does not prove the account still works, and Grok Build access
    belongs to the plan (SuperGrok / X Premium+), not the binary, so only a real turn answers
    "can I chat?". The `mcp` part rewrites the config and reads the same file back, and the
    diagnosis is attached because the status error tells the user to check again for detail.
    """
    host = _main()
    root = host.brain_root(brain)
    _rewrite_hub_config("grok", host.apply_grok_hub, root)
    report = await asyncio.to_thread(grok_cli.kiem_tra_nhanh)
    report["mcp"] = _hub_state(grok_cli.trang_thai_mcp, root, {"co_naota": False})
    report["chan_doan"] = _grok_diagnosis()
    return report


# There is no sign-in endpoint for `agy`, on purpose. Driving its login through a
# pseudo-terminal gave a tiny frozen terminal on Linux and never worked on Windows, and an
# `agy` user has a terminal anyway, so the card shows the command and a re-check button.


# --- Claude Code sign-in for account 1 ---------------------------------------

@router.post("/claude/login", name="claude_login")
def sign_claude_in():
    # A warm `claude` process would keep the login it started with.
    warm_pool.POOL.drop_kind("claude")
    return claude_cli.auth_login()


def _claude_signin_ready(strict=True) -> dict:
    """Bring an outdated CLI up to date before any Claude sign-in (claude_update.ensure_for_signin).

    The update runs in the background, and until it is done the answer is {ok: False,
    updating: True} so the card asks again. `strict` belongs to `claude auth login`: a CLI
    that stays too old stops that sign-in, which could only fail, while `setup-token` copes
    with older builds.
    """
    readiness = claude_update.ensure_for_signin(_main().find_claude_cli(), strict=strict)
    if readiness.get("updated"):
        # A newer binary may know newer models, and the warm process is still the old one.
        _main().models_cache().pop("anthropic-cli", None)
        _forget_claude_auth_cache()
        warm_pool.POOL.drop_kind("claude")
    return readiness


def _claude_signin_started(answer: dict, ready: dict) -> dict:
    """The sign-in answer, plus a note for the card about the CLI update that came first."""
    if not (answer.get("ok") and ready.get("updated")):
        return answer
    update = {"from": ready.get("from", ""), "to": ready.get("to", "")}
    return {**answer, "cli_updated": update}


def _signin_when_ready(strict: bool, begin) -> dict:
    """Run `begin` once the CLI is new enough to sign in; until then answer with the readiness."""
    ready = _claude_signin_ready(strict=strict)
    if ready.get("ok"):
        return _claude_signin_started(begin(), ready)
    return ready


@router.post("/claude/login-start")
def claude_login_start():
    """Sign Claude in from the page itself: returns a link to open (works on a headless VPS)."""
    return _signin_when_ready(True, lambda: _main().login_ui_start())


@router.post("/claude/login-code")
def claude_login_code(code: str = Form("")):
    """The code the user pastes after opening the sign-in link."""
    result = _main().login_ui_code(code)
    if result.get("ok"):
        _claude_main_signed_in()
    return result


def _forget_claude_auth_cache() -> None:
    """The CLI's remembered sign-in answer is stale once the credentials change."""
    claude_cli.auth_quen_cache()


def _claude_back_on_main() -> None:
    """The main Claude account has fresh credentials: the brain light turns green at once."""
    _engine_light_green("claude")
    _main().plan_main_signed_in("anthropic-cli")


def _claude_main_signed_in():
    """What follows a sign-in of the main Claude account, by pasted code or a local browser."""
    claude_cli._LOGIN.update(finalized=True)
    try:
        # The "no backup token" reminder counts from this sign-in and may ring once for it.
        stored = cfgmod.read_settings()
        claude_auth.backup_state_reset(stored.setdefault("model", {}), since=time.time())
        cfgmod.write_settings(stored)
    except Exception as exc:  # noqa: BLE001 - the sign-in itself has already worked
        _log_failure("[claude login] backup state", exc)
    # The old warm process keeps its login.
    warm_pool.POOL.drop_kind("claude")
    _claude_back_on_main()


@router.get("/claude/login-poll", name="claude_login_poll")
def poll_claude_signin():
    """Did the /claude/login-start sign-in finish without a code?

    With a browser on this machine the CLI completes the sign-in over localhost and the web
    page shows no code at all, so the card polls here while its code box is open.
    """
    login_env = claude_cli._LOGIN.get("env") or {}
    if login_env.get("CLAUDE_CONFIG_DIR"):
        # An extra account is signing in; plan-accounts polls that one.
        return {"ok": True, "waiting": False, "connected": False}
    state = claude_cli.auth_login_ui_poll()
    if state.get("connected") and not claude_cli._LOGIN.get("finalized"):
        _claude_main_signed_in()
    return state


@router.post("/claude/logout")
def claude_logout():
    result = _main().auth_logout()
    # Disconnecting stops Claude Code here, and a long-lived token would keep it signed in.
    _claude_token_forget()
    warm_pool.POOL.drop_kind("claude")
    _refresh_engines_light()
    return result


# --- Long-lived Claude Code token (claude_auth.TOKEN) ------------------------
# A plan sign-in can run out and halt every bot and job. A `claude setup-token` token lasts a
# year and is Anthropic's own answer for unattended work. The card gets one by running that
# command (a link, then the code shown on the page) or takes one pasted in.
def _claude_token_save(raw: str) -> dict:
    """Check and store a long-lived token, then move Claude Code onto it."""
    token = claude_auth.clean_token(raw)
    if not claude_auth.valid_token(token):
        return {"ok": False, "error": _say("bad_token")}
    settings = cfgmod.read_settings()
    model = settings.setdefault("model", {})
    model["claude_oauth_token"] = token
    model["claude_oauth_token_at"] = int(time.time())
    model["claude_auth"] = claude_auth.TOKEN
    claude_auth.backup_state_reset(model)
    cfgmod.write_settings(settings)
    _forget_claude_auth_cache()
    warm_pool.POOL.drop_kind("claude")
    _claude_back_on_main()
    _log("[claude token] a long-lived token was saved; Claude Code runs on it")
    return _ok(token=claude_auth.token_info())


def _claude_token_soon(info: dict[str, Any]) -> None:
    """One bell notice a day in the last week of the long-lived token's year.

    connect_health's engine probe calls this every few minutes; the dedup key holds it to a
    single notice per day.
    """
    try:
        day = day_month_year(info.get("expires_at"))
        notice = localefmt.chu(
            f"Token dài hạn của Claude hết hạn ngày {day}. Vào trang Chọn Models, thẻ Claude Code, "
            "bấm Làm token mới (đăng nhập claude.ai một lần) để bot và việc nền không bị dừng.",
            f"The long-lived Claude token expires on {day}. On the Models page, Claude Code card, "
            "click Get a new token (one claude.ai sign-in) so bots and background work do not stop.")
        important_notice(notice, "claude-token-soon:" + time.strftime("%Y-%m-%d"))
    except Exception as exc:  # noqa: BLE001
        _log(f"[claude token] reminder: {_exc_text(exc)}")


def _claude_probe_checks() -> None:
    """connect_health.on_probe: the Claude card's own checks, each kept apart from the other."""
    for check in _main().probe_checks():
        try:
            check()
        except Exception as exc:  # noqa: BLE001 - a missed notice never blocks the next one
            _log_failure(f"[claude probe] {check.__name__}", exc)


@router.post("/claude/token", name="claude_token_save")
def save_pasted_claude_token(token: str = Form("")):
    """A token pasted on the card (made by `claude setup-token` on any machine)."""
    return _claude_token_save(token)


def _claude_token_forget() -> bool:
    """Drop the long-lived token and leave token mode; True when a token had been stored."""
    claude_setup_token.stop()
    settings = cfgmod.read_settings()
    model = settings.setdefault("model", {})
    had_token = bool(model.get("claude_oauth_token"))
    if not had_token and claude_auth.che_do(settings) != claude_auth.TOKEN:
        return False
    model.update(claude_oauth_token="", claude_oauth_token_at=0)
    claude_auth.backup_state_reset(model)
    if claude_auth.che_do(settings) == claude_auth.TOKEN:
        model["claude_auth"] = claude_auth.SUBSCRIPTION
    cfgmod.write_settings(settings)
    _forget_claude_auth_cache()
    return had_token


@router.delete("/claude/token")
def claude_token_remove():
    """Forget the token; Claude Code returns to the machine's own sign-in."""
    removed = _claude_token_forget()
    warm_pool.POOL.drop_kind("claude")
    _refresh_engines_light()
    return _ok(removed=removed)


@router.post("/claude/token/start")
def claude_token_start():
    """Run `claude setup-token` and return its sign-in link."""
    return _signin_when_ready(False, lambda: claude_setup_token.start(_main().find_claude_cli()))


@router.post("/claude/token/code")
def claude_token_code(code: str = Form("")):
    """Feed the sign-in page's code to the command and store the token it prints."""
    sent = claude_setup_token.send_code(code)
    if not sent.get("ok"):
        return sent
    return _claude_token_save(claude_setup_token.take_token() or sent.get("token") or "")


@router.get("/claude/token/poll", name="claude_token_poll")
def poll_claude_token():
    """The command can finish without a code when a local browser answers it; then store the token."""
    state = claude_setup_token.poll()
    if state.get("token"):
        return _claude_token_save(claude_setup_token.take_token() or state["token"])
    shown = {key: value for key, value in state.items() if key != "token"}
    return {"ok": not state.get("ended"), **shown}


# --- MCP servers Naota manages for the Claude Code engine --------------------

@router.get("/mcp/list", name="mcp_list")
async def list_mcp_servers():
    return {"servers": mcp_store.list_servers(), "strict": _main().strict_mcp()}


def _register_oauth_server(name: str, body: dict):
    """Native registration of an OAuth server: (error answer or None, also added to Codex)."""
    url = (body.get("url") or "").strip()
    # Claude Code then runs the OAuth itself (one `/mcp` sign-in in a terminal).
    native = mcp_native_add(name, url, body.get("transport", "http"), None,
                            body.get("client_id") or None)
    if not native.get("ok"):
        return _refused(native.get("error") or native.get("out") or _say("native_add_failed")), False
    # The hub cannot carry OAuth servers, so Codex gets its own copy when it is installed;
    # the user signs in there once with `codex mcp login <name>`.
    if not claude_cli.find_codex_cli():
        return None, False
    return None, bool(codex_mcp_native_add(name, url=url).get("ok"))


@router.post("/mcp/add", name="mcp_add")
async def add_mcp_server(request: Request):
    body = await _json_body(request)
    name = (body.get("name") or "").strip()
    if not name:
        return _refused(_say("no_server_name"))
    oauth = (body.get("auth") or "header") == "oauth"
    codex_added = False
    if oauth:
        failure, codex_added = _register_oauth_server(name, body)
        if failure is not None:
            return failure
    server_id = mcp_store.add_server(body)
    _main().after_mcp_change()
    return _ok(id=server_id, oauth=oauth, codex=codex_added)


@router.post("/mcp/probe")
async def mcp_probe_route(request: Request):
    """Before saving, the "Add MCP" form asks whether a URL is open, wants a sign-in or an API key."""
    body = await _json_body(request)
    import mcp_probe
    return await mcp_probe.probe_mcp(body.get("url"), body.get("key") or "")


@router.post("/mcp/update", name="mcp_update")
async def update_mcp_server(request: Request):
    body = await _json_body(request)
    changed = mcp_store.update_server(body.get("id"), body)
    _main().after_mcp_change(profile=False)
    return {"ok": changed}


def _forget_native_copies(server_name: str) -> None:
    """An OAuth server was registered natively in Claude Code, and in Codex when present."""
    mcp_native_remove(server_name)
    if claude_cli.find_codex_cli():
        codex_mcp_native_remove(server_name)


@router.post("/mcp/delete", name="mcp_delete")
async def delete_mcp_server(request: Request):
    """The older address of /connect/delete; the clean-up is the same one (purge.py)."""
    body = await _json_body(request)
    target_id = body.get("id")
    row = next((s for s in mcp_store.list_servers() if s["id"] == target_id), None)
    if not row:
        return {"ok": False}
    import purge
    report = await purge.purge_connection(target_id)
    if report.get("ok"):
        if row.get("auth") == "oauth" and row.get("name"):
            _forget_native_copies(row["name"])
        _main().after_mcp_change()
    return report


@router.post("/mcp/toggle", name="mcp_toggle")
async def toggle_mcp_server(request: Request):
    body = await _json_body(request)
    state = mcp_store.toggle_server(body.get("id"))
    _main().after_mcp_change()
    return {"ok": state is not None, "enabled": state}


@router.post("/mcp/strict", name="mcp_strict")
async def set_mcp_strict(request: Request):
    body = await _json_body(request)
    settings = cfgmod.read_settings()
    settings.setdefault("mcp", {})["strict"] = bool(body.get("strict"))
    cfgmod.write_settings(settings)
    return _ok()


@router.get("/mcp/ambient", name="mcp_ambient")
def list_cli_own_mcp():
    """Each CLI's own MCP servers, for display only.

    `servers` is Claude Code's list (synced from claude.ai); `codex_servers` is Codex's own
    list in ~/.codex/config.toml, which the ChatGPT engine also loads because Naota's profile
    only layers on top of it.
    """
    return {
        "servers": mcp_native_list(),
        "codex_servers": codex_mcp_native_list(),
    }


@router.get("/mcp/native-status", name="mcp_native_status_ep")
def native_mcp_status(name: str = Query(...), engine: str = Query("claude")):
    if engine == "codex":
        return codex_mcp_native_status(name)
    return mcp_native_status(name)


@router.post("/mcp/oauth-auth", name="mcp_oauth_auth")
async def open_mcp_signin_terminal(request: Request):
    """Open a terminal for an MCP OAuth sign-in (local machine only).

    By default it runs claude for the user to type /mcp; with {"engine": "codex", "name": ...}
    it runs `codex mcp login <name>` for Codex's own list.
    """
    body = await _request_dict_lenient(request) or {}
    if body.get("engine") == "codex":
        return codex_mcp_open_login_terminal(body.get("name") or "")
    return mcp_open_auth_terminal()


# --- Connector catalog (several accounts per connector) and the MCP hub ------

_HUB_FORBIDDEN = {"error": "forbidden", "detail": "the hub only answers this machine"}


@router.post("/hub/mcp", name="hub_mcp")
async def serve_mcp_hub(request: Request):
    """The MCP hub endpoint Claude Code and Codex connect to, with its own bearer token.

    Only callers on this machine are served: every engine reaches the hub through
    `mcp_hub.hub_url()`, which is always 127.0.0.1, so nothing legitimate arrives through a
    tunnel, a reverse proxy or the LAN. The bearer check in `handle_http` remains the second
    lock, since that long-lived value sits in engine configs on disk.
    """
    if not _main().direct_local_request(request):
        return JSONResponse(_HUB_FORBIDDEN, status_code=403)
    return await mcp_hub.handle_http(request)


def _removed_connector(every: dict, connector_id: str) -> dict:
    meta = every.get(connector_id) or {}
    return {"id": connector_id,
            "name": meta.get("name") or connector_id,
            "icon": meta.get("icon") or "plug",
            "category": meta.get("category") or "Khác"}


@router.get("/connect/catalog")
def connect_catalog():
    """The connector catalog for the page, plus connectors the owner removed and orphaned links.

    `catalog` already excludes removed connectors (filtered in `mcp_catalog.load`), so the
    "Removed" area with its reinstall buttons is built from `tat_ca()`, the full list.
    Plain `def`: it reads the catalog, the connection store and the pack ledger several times,
    which as `async def` would all run on the event loop whenever the page opened.
    """
    every = mcp_catalog.tat_ca()
    gone = (_removed_connector(every, cid) for cid in core_off.da_go("connectors"))
    host = _main()
    return {
        "catalog": mcp_catalog.public_catalog(),
        "connections": mcp_store.list_connections(),
        "removed": sorted(gone, key=lambda entry: entry["name"]),
        "orphans": mcp_store.orphans(),
        "companions": _companion_packs(),
        "strict": host.strict_mcp(),
        "hub": host.hub_enabled(),
    }


def _companion_packs() -> list:
    """Packs worth suggesting beside the linked connectors (pack_install.companion_packs).

    Only a hint, so a failure gives an empty list instead of a broken page.
    """
    try:
        import pack_install
        linked = {conn.get("connector_id") for conn in mcp_store.list_connections()}
        return pack_install.companion_packs(mcp_catalog.load(), linked)
    except Exception as exc:  # noqa: BLE001
        _log_failure("[connect] companion packs", exc)
        return []


# Naota Gate card on the Connections page: the brain the Gate uses when an outside AI names
# none (claude.ai cannot send a header). Rules in gate_brain.py, card in dashboard/gate-brain.js.
@router.get("/gate/brains", name="gate_brains_get")
def gate_brain_card():
    import gate_brain
    return gate_brain.card_state()


@router.post("/gate/default-brain", name="gate_default_brain_set")
async def set_gate_default_brain(request: Request):
    """Body {"brain": "<brain folder>"}; "" restores "the brain used last"."""
    import gate_brain
    try:
        body = await _json_body(request)
    except Exception:  # noqa: BLE001 - a broken body is refused just below
        body = None
    if not (isinstance(body, dict) and isinstance(body.get("brain", ""), str)):
        return _refused(_say("bad_data"))
    saved, problem = await asyncio.to_thread(gate_brain.set_default, body.get("brain") or "")
    if not saved:
        return _refused(problem)
    return _ok(default=gate_brain.configured_folder())


def register(app, deps: ModelSigninDeps) -> None:
    """Attach the startup hooks in their historical order, then mount the routes."""
    _wiring["deps"] = deps
    hooks = (
        _widen_io_pool,
        _reply_lang_to_profile,
        _prime_kept_values,
        _warm_shared_ssl,
        _usage_ledger_compact_on_start,
        _routing_migrate_on_start,
        deps.claude_update_hook,
        deps.agy_update_hook,
        _codex_log_janitor_start,
    )
    for hook in hooks:
        app.on_event("startup")(hook)
    app.include_router(router)
