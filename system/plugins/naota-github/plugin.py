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
except Exception:  # loaded outside the server: no running-turn registry to ask
    luot_dang_chay = None

OPS = ("status", "next", "cancel", "review", "review_skip", "rerun")
_PR_OPS = frozenset(("review", "review_skip", "rerun"))
_WEB = "web:"
_DONT_PROMISE = "Nói với người dùng đúng như vậy, đừng hứa tự báo."

# How each CI and merge state reads in the status lines.
_CI_TEXT = dict(
    none="chưa đẩy",
    pending="chờ CI",
    running="CI đang chạy",
    green="CI xanh",
    red="CI đỏ",
    no_ci="repo không có CI",
    cancelled="CI bị huỷ",
)
_MERGE_TEXT = dict(
    no_pr="chưa có PR",
    pr_open="PR đang mở",
    ready="sẵn sàng merge",
    merged="đã merge",
    conflict="xung đột",
    merge_failed="merge hỏng",
)


def _work():
    import github_work

    return github_work


def _text(args, key: str) -> str:
    value = (args or {}).get(key)
    return str(value or "").strip()


def _web_session(args, ctx) -> str:
    """Session id of the web chat this call belongs to, or '' outside a web chat."""
    chat = _text(args, "chat_id")
    if not chat and luot_dang_chay is not None and ctx.vault_root:
        try:
            chat = luot_dang_chay.doan_chat_id(ctx.vault_root) or ""
        except Exception:
            chat = ""
    return chat.removeprefix(_WEB) if chat.startswith(_WEB) else ""


def _describe_repo(row: dict) -> list:
    ci = row["ci"]
    # A PR merged while Naota could not reach GitHub can keep a stale pending mark: not news.
    if row["integ"] == "merged" and ci in ("pending", "running"):
        ci_text = ""
    else:
        ci_text = _CI_TEXT.get(ci, ci)
    extras = [
        row.get("pr_url") or "",
        "kiểm tra sau merge ĐỎ" if row.get("post_merge") == "red" else "",
        ("kẹt: " + row["stuck_reason"]) if row.get("stuck_reason") else "",
        "đang review chéo" if row.get("reviewing") else "",
    ]
    head = [row["full_name"], row.get("branch") or "", ci_text]
    head.append(_MERGE_TEXT.get(row["integ"], row["integ"]))
    out = [" · ".join(bit for bit in head + extras if bit)]
    for f in row.get("review_open") or []:
        out.append(
            "  phát hiện review chờ người dùng quyết: "
            f"{f.get('file')}:{f.get('line')} {f.get('problem')}"
        )
    return out


def _status(sid: str, _args=None) -> str:
    state = _work().session_state(sid)
    if not state["repos"]:
        return "Khung chat này chưa có việc GitHub nào (chưa đẩy lên lần nào)."
    out = []
    for row in state["repos"]:
        out += _describe_repo(row)
    out += [f"việc kế tiếp #{job['id']}: {job['text']}" for job in state.get("queue") or []]
    return "\n".join(out)


def _next(sid: str, args) -> str:
    wanted = _text(args, "text")
    if not wanted:
        return "ERROR: thiếu text - việc kế tiếp người dùng đã giao."
    try:
        job = _work().queue_next(sid, wanted)
    except ValueError as exc:
        return f"ERROR: {exc}"
    return (
        f"Đã xếp việc kế tiếp #{job['id']}. Khi mọi PR của khung chat này đã merge và kiểm tra "
        "sau merge qua, Naota tự mở một lượt mới để làm việc này. " + _DONT_PROMISE
    )


def _cancel(sid: str, args) -> str:
    try:
        outcome = _work().cancel_next(sid, int((args or {}).get("id") or 0))
    except (TypeError, ValueError):
        return "ERROR: id phải là số (xem op=status)."
    if not outcome["cancelled"]:
        return "Không có việc kế tiếp đang chờ mang mã đó."
    return "Đã bỏ việc kế tiếp."


def _repo(sid: str, name: str) -> str:
    """Full name of the open PR's repo the call is about, or an ERROR line to hand back."""
    candidates = [
        row["full_name"]
        for row in _work().session_state(sid)["repos"]
        if row.get("pr_number") and row.get("integ") != "merged"
    ]
    if name:
        key = name.lower()
        for full in candidates:
            if key == full.lower() or key == full.rsplit("/", 1)[-1].lower():
                return full
        return f"ERROR: khung chat này không có PR đang mở cho repo {name}."
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        return "ERROR: khung chat này chưa có PR nào đang mở."
    return "ERROR: có nhiều PR đang mở, hỏi lại người dùng repo nào: " + ", ".join(candidates)


async def _review(sid: str, repo: str, provider: str) -> str:
    # A coroutine on purpose: the host awaits it on the event loop, and starting the review
    # task needs that loop.
    import github_repos

    try:
        started = _work().review_now(sid, repo, provider)
    except github_repos.RepoError as exc:
        return f"ERROR: {exc}"
    return (
        f"Đã bắt đầu review chéo {repo} bằng {started['reviewer']}. Chạy nền, kết quả tự hiện "
        "trong khung chat này, Naota chưa merge cho tới khi có kết quả. " + _DONT_PROMISE
    )


async def _rerun(sid: str, repo: str) -> str:
    import github_repos

    try:
        outcome = await _work().rerun_ci(sid, repo)
    except github_repos.RepoError as exc:
        return f"ERROR: {exc}"
    return (
        f"Đã chạy lại CI của {repo}: {', '.join(outcome['rerun'])}. Naota theo dõi kết quả, xanh "
        "thì merge theo cài đặt của repo, đỏ thì mở lượt sửa như thường. " + _DONT_PROMISE
    )


async def _skip(sid: str, repo: str) -> str:
    import github_repos

    try:
        outcome = await _work().review_skip(sid, repo)
    except github_repos.RepoError as exc:
        return f"ERROR: {exc}"
    merged = (((outcome or {}).get("row") or {}).get("integ")) == "merged"
    if merged:
        return "Đã bỏ qua các phát hiện và merge."
    return (
        "Đã bỏ qua các phát hiện. PR chưa merge (CI chưa xanh hoặc repo chưa cho merge), Naota "
        "merge khi đủ điều kiện."
    )


def _pr_action(sid: str, op: str, args):
    """review, review_skip, rerun: settle the repo first, then return the coroutine to await."""
    repo = _repo(sid, _text(args, "repo"))
    if repo.startswith("ERROR"):
        return repo
    if op == "review":
        return _review(sid, repo, _text(args, "provider"))
    return _rerun(sid, repo) if op == "rerun" else _skip(sid, repo)


_PLAIN = {"status": _status, "next": _next, "cancel": _cancel}


def _chay(args, ctx):
    op = _text(args, "op").lower()
    sid = _web_session(args, ctx)
    if not sid:
        return (
            "ERROR: chỉ dùng được trong khung chat web có gắn repo GitHub. Truyền chat_id dạng "
            "web:<mã phiên> lấy từ khối KÊNH HỘI THOẠI HIỆN TẠI."
        )
    _work()  # fail here, before any op, when the server's GitHub module is missing
    if op in _PR_OPS:
        return _pr_action(sid, op, args)
    handler = _PLAIN.get(op)
    if handler is None:
        return "ERROR: op phải là status, next, cancel, review, review_skip hoặc rerun."
    return handler(sid, args)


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


def _params() -> dict:
    def text(hint):
        return {"type": "string", "description": hint}

    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": [*OPS]},
            "repo": text("owner/repo khi khung chat có nhiều PR (op=review, review_skip, rerun)"),
            "provider": text(
                "Engine review khi người dùng chỉ định, ví dụ deepseek, groq, gemini, "
                "anthropic-cli (op=review)"
            ),
            "text": text("Việc kế tiếp (op=next)"),
            "id": {"type": "integer", "description": "Mã của việc kế tiếp (op=cancel)"},
            "chat_id": text("Khung chat dạng web:<mã phiên>; bỏ trống để tự nhận"),
        },
        "required": ["op"],
    }


def register(ctx):
    ctx.register_tool(
        "naota_github",
        _ABOUT,
        _chay,
        schema=_params(),
        min_mode="safe",
        emoji="🐙",
    )
