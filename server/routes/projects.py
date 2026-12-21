"""Projects: groups of chats the owner makes, with their documents, links, repos and notes.

Deleting a project only removes the label; its chats stay where they are.

Every file path is checked against the brain the PROJECT belongs to (`project["brain"]`), never a
brain the client names. A path only means something inside that brain, and trusting the client
would let a project reach into another brain's files past the `_safe_path` fence."""

import asyncio
from functools import partial
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Form, Query
from fastapi.responses import JSONResponse

import localefmt
import sessions
from routes.chat_sessions import (
    _http_url_refusal,
    _not_found,
    _pin_reply,
    agent_history_channels,
    secret_text_refusal,
    unread_skip,
)

router = APIRouter()


class ProjectsDeps(NamedTuple):
    """What main.py lends this module; every entry is called at use time."""

    get_store: Callable[[], Any]
    brain_keys: Callable[..., Any]
    asset_target: Callable[..., Any]
    asset_missing: Callable[[], Any]
    repo_names_form: Callable[[str], list]
    # async (brain, names it has, names wanted) -> (final names, refusal response or None)
    repos_prepare: Callable[..., Any]


_wired: list = []  # the ProjectsDeps given to register(), once it has been called


def _deps() -> ProjectsDeps:
    return _wired[-1]


def _store():
    return _deps().get_store()


def _refuse(vi: str, en: str, **extra) -> JSONResponse:
    return JSONResponse({**extra, "error": localefmt.chu(vi, en)}, status_code=400)


def _with_project(project_id: str, action, owner_text=None):
    """`action(project)` for a project that exists, the 404 for one that does not.

    With `owner_text`, text the owner typed is scanned first (after the 404) and refused when it
    looks like a secret or an injected command."""
    project = _store().get_project(project_id)
    if not project:
        return _not_found()
    refused = None if owner_text is None else secret_text_refusal(owner_text)
    return refused or action(project)


def _asset_target(brain: str, path: str):
    """main's fence for an attached path: (stored, name, is_folder), None when missing, ValueError
    when the path leaves the brain."""
    return _deps().asset_target(brain, path)


def _home_brain(project: dict) -> str:
    return project.get("brain") or "brain"


@router.get("/projects")
def projects_list(
    brain: str = Query(None),
    skip: str = Query(""),
    channel: str = Query(""),
    bots: int = Query(0),
):
    """Projects of one brain, plus `ungrouped_unread` (unread chats outside every project, the dot
    on "Chưa xếp nhóm") and whether projects are picked automatically. Chats in `skip` are still
    running or open on screen and are left out of every unread count (see unread_skip).

    `channel` and `bots` narrow the counts to ONE history column of the Partners page, the same
    pair `GET /sessions` takes, so a project's number matches what that assistant's column lists
    once the project is chosen."""
    import project_match

    store = _store()
    hidden = unread_skip(skip)
    column = (channel or "").strip() or None
    scope = {
        "skip": hidden,
        "channel": column,
        "also_channels": agent_history_channels(brain, column) if column and bots else [],
    }
    listed = store.list_projects(brain=brain, **scope)
    outside = store.count_unread(brain=_deps().brain_keys(brain), project="none", **scope)
    answer = {"projects": listed, "ungrouped_unread": outside}
    answer.update({"auto_project": project_match.auto_on()})
    return answer


@router.post("/projects")
def projects_create(
    name: str = Form(...),
    icon: str = Form(""),
    brain: str = Form("brain"),
):
    if (name or "").strip():
        new_id = _store().create_project(name, icon=icon, brain=brain or "brain")
        return {"ok": True, "id": new_id}
    return _refuse("thiếu tên project", "missing project name")


@router.get("/projects/{project_id}")
def projects_get(project_id: str):
    """A whole project (instructions, files, links), loaded only when its panel opens. `GET
    /projects` stays light, with counts and a has-instructions flag, because the sidebar redraws it
    on every brain switch, filter change or new chat."""
    whole = _store().get_project_full(project_id)
    return {"ok": True, "project": whole} if whole else _not_found()


@router.post("/projects/{project_id}/update")
def projects_update(
    project_id: str,
    name: str = Form(None),
    icon: str = Form(None),
    instructions: str = Form(None),
):
    def apply(_project):
        _store().update_project(project_id, name=name, icon=icon, instructions=instructions)
        return {"ok": True}

    return _with_project(project_id, apply)


# ---- Documents and links of a project ---------------------------------------------------------

@router.post("/projects/{project_id}/files")
def projects_add_file(
    project_id: str,
    path: str = Form(...),
    name: str = Form(""),
):
    def attach(project):
        try:
            # Checked before anything is stored: the store has no idea which brain it lives in.
            # A file or a whole folder is accepted, the folder saved with a trailing "/".
            target = _asset_target(project.get("brain") or "brain", path)
        except ValueError as bad:
            return JSONResponse({"error": str(bad)}, status_code=400)
        if not target:
            return _deps().asset_missing()
        stored, real_name, is_folder = target
        new_id = _store().add_project_file(project_id, stored, name or real_name)
        if new_id:
            return {"ok": True, "id": new_id, "dir": is_folder}
        return _refuse("thiếu đường dẫn", "missing path")

    return _with_project(project_id, attach)


@router.post("/projects/{project_id}/files/{file_id}/delete")
def projects_del_file(project_id: str, file_id: str):
    """Detaches a document from the project. The file stays on disk: it belongs to the brain."""
    detach = partial(_store().remove_project_file, project_id, file_id)
    return _with_project(project_id, lambda _p: {"ok": detach()})


@router.post("/projects/{project_id}/files/{file_id}/pin")
def projects_pin_file(
    project_id: str,
    file_id: str,
    pinned: str = Form("1"),
):
    setter = partial(_store().set_project_file_pinned, project_id, file_id)
    return _with_project(project_id, lambda _p: _pin_reply(pinned, setter))


@router.post("/projects/{project_id}/links")
def projects_add_link(
    project_id: str,
    url: str = Form(...),
    label: str = Form(""),
):
    clean = (url or "").strip()

    def attach(_project):
        refusal = _http_url_refusal(clean)
        return refusal or {"ok": True, "id": _store().add_project_link(project_id, clean, label)}

    return _with_project(project_id, attach)


@router.post("/projects/{project_id}/links/{link_id}/delete")
def projects_del_link(project_id: str, link_id: str):
    detach = partial(_store().remove_project_link, project_id, link_id)
    return _with_project(project_id, lambda _p: {"ok": detach()})


# ---- GitHub repos of a project ------------------------------------------------------------------

def _find_project(project_id: str):
    return _store().get_project(project_id)


def _repo_names(project_id: str) -> list:
    return _store().project_repo_names(project_id)


def _save_repos(project_id: str, names: list) -> dict:
    """Stores the new repo list and answers with it as read back. Blocking SQLite: use a thread."""
    store = _store()
    change = store.set_project_repos(project_id, names)
    return {"ok": True, "repos": store.list_project_repos(project_id), **change}


@router.post("/projects/{project_id}/repos")
async def projects_set_repos(project_id: str, repos: str = Form("")):
    """Replaces the project's GitHub repos with the comma separated set the repo picker sends.

    Each chat of the project picks them up on its next turn, on a branch of its own
    (github_repos.seed_session); a repo dropped here stays on chats that already have it. The
    brain is the project's, never one the client sends."""
    project = await asyncio.to_thread(_find_project, project_id)
    if not project:
        return _not_found()
    wanted = _deps().repo_names_form(repos)
    most = sessions.PROJECT_REPOS_MAX
    if len(wanted) > most:
        vi_text = f"Mỗi project chỉ gắn được tối đa {most} repository"
        return _refuse(vi_text, f"Each project can have at most {most} repositories", ok=False)
    have = await asyncio.to_thread(_repo_names, project_id)
    final, refusal = await _deps().repos_prepare(_home_brain(project), have, wanted)
    if refusal:
        return refusal
    return await asyncio.to_thread(_save_repos, project_id, final)


# ---- Notes Naota keeps about a project ---------------------------------------------------------
# The same rows the `naota_project` tool writes during work. Here the owner is the one typing, so
# every note saved or edited through these routes is marked `source="owner"`: owner notes are
# listed first and never evicted to make room. The secret scan applies all the same.

def _note_cap_reply() -> JSONResponse:
    most = sessions.PROJECT_NOTES_CAP
    vi_text = f"Chưa lưu được: ghi chú trống, hoặc project đã đủ {most} ghi chú của bạn"
    en_text = f"Not saved: the note is empty, or the project already holds {most} of your notes"
    return _refuse(vi_text, en_text)


@router.post("/projects/{project_id}/notes")
def projects_add_note(
    project_id: str,
    text: str = Form(...),
    kind: str = Form("fact"),
):
    def save(_project):
        note = _store().add_project_note(project_id, text, kind=kind, source="owner")
        if not note["id"]:
            return _note_cap_reply()
        return {"ok": True, "id": note["id"], "created": note["created"]}

    return _with_project(project_id, save, owner_text=text)


@router.post("/projects/{project_id}/notes/{note_id}/update")
def projects_update_note(
    project_id: str,
    note_id: str,
    text: str = Form(None),
    kind: str = Form(None),
):
    def edit(_project):
        store = _store()
        changes = {"text": text, "kind": kind, "source": "owner"}
        return {"ok": store.update_project_note(project_id, note_id, **changes)}

    return _with_project(project_id, edit, owner_text=text or "")


@router.post("/projects/{project_id}/notes/{note_id}/delete")
def projects_del_note(project_id: str, note_id: str):
    forget = partial(_store().remove_project_note, project_id, note_id)
    return _with_project(project_id, lambda _p: {"ok": forget()})


@router.post("/projects/{project_id}/describe")
def projects_describe_asset(
    project_id: str,
    kind: str = Form(...),
    ref: str = Form(...),
    description: str = Form(""),
):
    """Saves a one-line description of an attached file (`kind=file`, `ref` is the stored path) or
    link (`kind=link`, `ref` is the URL). An empty description removes it."""

    def describe(_project):
        noted = _store().set_project_asset_note(project_id, kind, ref, description, source="owner")
        return {"ok": True} if noted else _not_found()

    return _with_project(project_id, describe, owner_text=description)


@router.post("/projects/{project_id}/links/{link_id}/pin")
def projects_pin_link(
    project_id: str,
    link_id: str,
    pinned: str = Form("1"),
):
    setter = partial(_store().set_project_link_pinned, project_id, link_id)
    return _with_project(project_id, lambda _p: _pin_reply(pinned, setter))


@router.post("/projects/{project_id}/pin")
def projects_pin(project_id: str, pinned: str = Form("1")):
    """Pins a project to the top of the sidebar; pinned=0 unpins it.

    Only the display order changes. The file and link pins above are a different thing: they
    decide what is loaded into the prompt ahead of time."""
    setter = partial(_store().set_project_pinned, project_id)
    return _with_project(project_id, lambda _p: _pin_reply(pinned, setter))


@router.post("/projects/{project_id}/delete")
def projects_delete(project_id: str):
    remove = partial(_store().delete_project, project_id)
    return _with_project(project_id, lambda _p: {"ok": True, "detached": remove()})


# The wording /openapi.json shows for each route. It is the API text clients already read, so it
# stays as it was while the docstrings above explain the code; register() puts it on the routes.
_OPENAPI_TEXT = {
    "projects_list": (
        "Projects of a brain, plus `ungrouped_unread` (unread chats outside every project, "
        "the dot on \"Chưa xếp nhóm\")\nand the state of the auto-project switch. `skip` lists "
        "chats still running or open on screen, which no unread count\nincludes "
        "(_unread_skip).\n\n`channel` and `bots` scope the counts to ONE history column of the "
        "Partners page, the same pair `GET /sessions`\ntakes, so a project's number matches "
        "what that assistant's column lists once the project is picked."
    ),
    "projects_get": (
        "A whole project (instructions, files, links), fetched only when its panel opens. "
        "`GET /projects` stays light\nwith counts and a has-instructions flag, since the "
        "sidebar redraws it on every brain, filter or new chat."
    ),
    "projects_del_file": (
        "Detach a document from the project. The file stays on disk, it belongs to the brain."
    ),
    "projects_set_repos": (
        "Replace the project's GitHub repos with the comma separated set the repo picker "
        "sends. Each chat of the project\npicks them up on its next turn, on a branch of its "
        "own (github_repos.seed_session); a repo dropped here stays on\nchats that already "
        "have it. The brain is the project's, never one the client sends."
    ),
    "projects_describe_asset": (
        "Save a one-line description of an attached file (`kind=file`, `ref` = stored path) "
        "or link (`kind=link`,\n`ref` = URL). An empty description deletes it."
    ),
    "projects_pin": (
        "Pin a project to the top of the sidebar, or unpin it with pinned=0.\n\nPurely display "
        "order. The file and link pins above are different: they decide what is preloaded "
        "into the prompt."
    ),
}


def register(app, deps: ProjectsDeps) -> None:
    """Keeps main's helpers for the routes, then mounts them."""
    _wired.append(deps)
    for route in router.routes:
        if route.name in _OPENAPI_TEXT:
            route.description = _OPENAPI_TEXT[route.name]
    app.include_router(router)
