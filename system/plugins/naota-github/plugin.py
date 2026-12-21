"""Bundled plugin: tool `naota_github`, GitHub inside the chat (github-trong-chat-spec, 11.2).

The server (github_work) already pushes, opens the PR, follows CI and merges after every turn,
with no model in the loop (spec 4.1: the model never pushes or merges). What it cannot guess is
what the person wants done NEXT, once this PR is in. `op=next` stores that, and the server starts
it as a fresh turn of the same chat when every PR of the chat is merged and the post-merge checks
passed. A green CI on its own never creates new work.

Operations:
- status: the chat's repos, branch, PR, CI, merge state, why it is stuck, and the queued jobs.
- next text=...: queue a job the person asked for, to run after the merge. Only their request,
  never a plan you made up.
- cancel id=...: drop a queued job.
- review [repo] [provider]: the person wants a cross review of the chat's PR now. It runs in the
  background, the findings land in the chat and the merge waits for them. The reviewer defaults
  to the chat's own engine and model.
- review_skip [repo]: the person chose to skip the open findings; the merge goes ahead on green.
- rerun [repo]: the person wants the PR's red CI run again (a job that never started, a flaky
  runner). It reruns the failed GitHub Actions jobs of the PR head and needs Actions "Read and
  write" on Naota's GitHub token.
"""

from __future__ import annotations

try:
    import luot_dang_chay
except Exception:
    luot_dang_chay = None

_WEB = "web:"
_DONT_PROMISE = "Nói với người dùng đúng như vậy, đừng hứa tự báo."

_CI = {
    "none": "chưa đẩy",
    "pending": "chờ CI",
    "running": "CI đang chạy",
    "green": "CI xanh",
    "red": "CI đỏ",
    "no_ci": "repo không có CI",
    "cancelled": "CI bị huỷ",
}
_INTEG = {
    "no_pr": "chưa có PR",
    "pr_open": "PR đang mở",
    "ready": "sẵn sàng merge",
    "merged": "đã merge",
    "conflict": "xung đột",
    "merge_failed": "merge hỏng",
}


def _arg(args, key) -> str:
    return str((args or {}).get(key) or "").strip()


def _sid(args, ctx) -> str:
    """The web session id of the chat ('' when this is not a web chat)."""
    chat = _arg(args, "chat_id")
    if not chat and luot_dang_chay is not None and ctx.vault_root:
        try:
            chat = luot_dang_chay.doan_chat_id(ctx.vault_root) or ""
        except Exception:
            chat = ""
    if not chat.startswith(_WEB):
        return ""
    return chat[len(_WEB) :]


def _ci_label(row) -> str:
    # A merged PR may keep a stale "pending" CI mark (merged while Naota could not reach
    # GitHub); that is not news, so it is left out.
    if row["integ"] == "merged" and row["ci"] in ("pending", "running"):
        return ""
    return _CI.get(row["ci"], row["ci"])


def _repo_lines(row):
    parts = [row["full_name"], row.get("branch") or "", _ci_label(row)]
    parts.append(_INTEG.get(row["integ"], row["integ"]))
    if row.get("pr_url"):
        parts.append(row["pr_url"])
    if row.get("post_merge") == "red":
        parts.append("kiểm tra sau merge ĐỎ")
    if row.get("stuck_reason"):
        parts.append("kẹt: " + row["stuck_reason"])
    if row.get("reviewing"):
        parts.append("đang review chéo")
    yield " · ".join(part for part in parts if part)
    for found in row.get("review_open") or []:
        where = f"{found.get('file')}:{found.get('line')}"
        yield f"  phát hiện review chờ người dùng quyết: {where} {found.get('problem')}"


def _status(sid: str) -> str:
    import github_work

    state = github_work.session_state(sid)
    if not state["repos"]:
        return "Khung chat này chưa có việc GitHub nào (chưa đẩy lên lần nào)."
    lines = []
    for row in state["repos"]:
        lines.extend(_repo_lines(row))
    for queued in state.get("queue") or []:
        lines.append(f"việc kế tiếp #{queued['id']}: {queued['text']}")
    return "\n".join(lines)


def _queue_next(github_work, sid, args) -> str:
    text = _arg(args, "text")
    if not text:
        return "ERROR: thiếu text - việc kế tiếp người dùng đã giao."
    try:
        queued = github_work.queue_next(sid, text)
    except ValueError as exc:
        return f"ERROR: {exc}"
    return (
        f"Đã xếp việc kế tiếp #{queued['id']}. Khi mọi PR của khung chat này đã merge và kiểm tra "
        "sau merge qua, Naota tự mở một lượt mới để làm việc này. " + _DONT_PROMISE
    )


def _cancel_next(github_work, sid, args) -> str:
    try:
        result = github_work.cancel_next(sid, int((args or {}).get("id") or 0))
    except (TypeError, ValueError):
        return "ERROR: id phải là số (xem op=status)."
    if result["cancelled"]:
        return "Đã bỏ việc kế tiếp."
    return "Không có việc kế tiếp đang chờ mang mã đó."


def _on_pr(sid, args, op):
    """review / review_skip / rerun: pick the repo, then hand back the coroutine for the host."""
    repo = _repo(sid, _arg(args, "repo"))
    if repo.startswith("ERROR"):
        return repo
    if op == "rerun":
        return _rerun(sid, repo)
    if op == "review":
        return _review(sid, repo, _arg(args, "provider"))
    return _skip(sid, repo)


def _chay(args, ctx) -> str:
    op = _arg(args, "op").lower()
    sid = _sid(args, ctx)
    if not sid:
        return (
            "ERROR: chỉ dùng được trong khung chat web có gắn repo GitHub. Truyền chat_id dạng "
            "web:<mã phiên> lấy từ khối KÊNH HỘI THOẠI HIỆN TẠI."
        )
    import github_work

    if op == "status":
        return _status(sid)
    if op == "next":
        return _queue_next(github_work, sid, args)
    if op in ("review", "review_skip", "rerun"):
        return _on_pr(sid, args, op)
    if op == "cancel":
        return _cancel_next(github_work, sid, args)
    return "ERROR: op phải là status, next, cancel, review, review_skip hoặc rerun."


def _repo(sid: str, name: str) -> str:
    import github_work

    open_rows = [
        row
        for row in github_work.session_state(sid)["repos"]
        if row.get("pr_number") and row.get("integ") != "merged"
    ]
    if name:
        wanted = name.lower()
        for row in open_rows:
            full = row["full_name"]
            if wanted in (full.lower(), full.split("/")[-1].lower()):
                return full
        return f"ERROR: khung chat này không có PR đang mở cho repo {name}."
    if not open_rows:
        return "ERROR: khung chat này chưa có PR nào đang mở."
    if len(open_rows) == 1:
        return open_rows[0]["full_name"]
    names = ", ".join(row["full_name"] for row in open_rows)
    return "ERROR: có nhiều PR đang mở, hỏi lại người dùng repo nào: " + names


async def _review(sid: str, repo: str, provider: str) -> str:
    # Handed back as a coroutine so the host awaits it on the event loop, where the review
    # task can be started.
    import github_repos
    import github_work

    try:
        started = github_work.review_now(sid, repo, provider)
    except github_repos.RepoError as exc:
        return f"ERROR: {exc}"
    return (
        f"Đã bắt đầu review chéo {repo} bằng {started['reviewer']}. Chạy nền, kết quả tự hiện "
        "trong khung chat này, Naota chưa merge cho tới khi có kết quả. " + _DONT_PROMISE
    )


async def _rerun(sid: str, repo: str) -> str:
    import github_repos
    import github_work

    try:
        result = await github_work.rerun_ci(sid, repo)
    except github_repos.RepoError as exc:
        return f"ERROR: {exc}"
    jobs = ", ".join(result["rerun"])
    return (
        f"Đã chạy lại CI của {repo}: {jobs}. Naota theo dõi kết quả, xanh thì merge theo cài đặt "
        "của repo, đỏ thì mở lượt sửa như thường. " + _DONT_PROMISE
    )


async def _skip(sid: str, repo: str) -> str:
    import github_repos
    import github_work

    try:
        result = await github_work.review_skip(sid, repo)
    except github_repos.RepoError as exc:
        return f"ERROR: {exc}"
    if ((result or {}).get("row") or {}).get("integ") == "merged":
        return "Đã bỏ qua các phát hiện và merge."
    return (
        "Đã bỏ qua các phát hiện. PR chưa merge (CI chưa xanh hoặc repo chưa cho merge), Naota "
        "merge khi đủ điều kiện."
    )


_ABOUT = (
    "GitHub của khung chat này. Sau mỗi lượt có sửa code, Naota TỰ kiểm tra, commit, đẩy lên, "
    "mở PR, theo dõi CI và merge theo cài đặt của repo; bạn không làm những việc đó và không hứa "
    "'xong em báo'. "
    "op=status: trạng thái nhánh, PR, CI, merge và lý do kẹt. op=next text=...: xếp MỘT việc "
    "người dùng đã giao để Naota tự làm sau khi PR hiện tại merge xong (chỉ việc người dùng yêu "
    "cầu, không phải kế hoạch bạn tự nghĩ ra). op=cancel id=...: bỏ một việc đang chờ. "
    "op=review [repo] [provider]: CHỈ dùng khi người dùng bảo review chéo PR; chạy nền, mặc "
    "định bằng chính engine đang chat. op=review_skip [repo]: người dùng chọn bỏ qua các phát "
    "hiện review và cho merge. Người dùng bảo sửa các phát hiện thì bạn tự sửa code ngay trong "
    "lượt này. op=rerun [repo]: người dùng bảo chạy lại CI đỏ của PR (job chưa chạy, máy chạy CI "
    "trục trặc); không dùng để lách một lỗi thật trong code."
)


def register(ctx):
    ctx.register_tool(
        "naota_github",
        _ABOUT,
        _chay,
        schema={
            "type": "object",
            "properties": {
                "op": {
                    "type": "string",
                    "enum": ["status", "next", "cancel", "review", "review_skip", "rerun"],
                },
                "repo": {
                    "type": "string",
                    "description": "owner/repo khi khung chat có nhiều PR "
                    "(op=review, review_skip, rerun)",
                },
                "provider": {
                    "type": "string",
                    "description": "Engine review khi người dùng chỉ định, ví dụ deepseek, "
                    "groq, gemini, anthropic-cli (op=review)",
                },
                "text": {"type": "string", "description": "Việc kế tiếp (op=next)"},
                "id": {"type": "integer", "description": "Mã của việc kế tiếp (op=cancel)"},
                "chat_id": {
                    "type": "string",
                    "description": "Khung chat dạng web:<mã phiên>; bỏ trống để tự nhận",
                },
            },
            "required": ["op"],
        },
        min_mode="safe",
        emoji="🐙",
    )
