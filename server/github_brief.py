"""What the AI is told each turn about the repositories of its chat."""


def _state(row, pick):
    """One honest sentence about where the push and the pull request are, from Naota's own ledger."""
    if not row:
        return pick("chưa đẩy lần nào; Naota đẩy sau lượt này nếu có thay đổi",
                    "not pushed yet; Naota pushes after this turn if anything changed")
    bits = [f"exec={row['exec'] or 'idle'}", f"ci={row['ci'] or 'none'}", f"pr={row['integ'] or 'no_pr'}"]
    if row["integ"] == "merged":
        bits = [pick("PR trước đã gộp", "the previous PR is merged")]
    if row["branch"] and row["pushed_at"]:
        bits.append(pick("đã đẩy nhánh ", "pushed branch ") + row["branch"])
    if row["pr_url"]:
        bits.append(row["pr_url"])
    if (row["gate"] or {}).get("ship_failed"):
        bits.append(pick("LẦN ĐẨY GẦN NHẤT HỎNG, Naota tự thử lại", "THE LAST PUSH FAILED, Naota retries by itself"))
    if row["stuck_reason"]:
        bits.append(pick("đang kẹt: ", "stuck: ") + row["stuck_reason"])
    return ", ".join(bits)


def build_brief(sid, brain, desk, rules, jobs, lessons, pick):
    """The text for one turn, "" for a chat without repositories. Never raises: a chat must go on."""
    try:
        rows = desk.repair(sid, brain)
        if not rows:
            return ""
        work = {str(r["full_name"]).lower(): r for r in jobs(sid)}
        out = [pick("# Kho GitHub của cuộc chat này", "# GitHub repositories of this chat")]
        for row in rows:
            name = row["full_name"]
            out.append(f"\n## {name}")
            if not row["worktree"]:
                out.append(pick("Chưa có thư mục làm việc: kho này đang hỏng, nói chủ gỡ ra rồi gắn lại.",
                                "No working folder: this one is broken, ask the owner to detach and attach it again."))
                continue
            out.append(pick("- Thư mục: {t}\n- Nhánh: {b}, tách từ {o}\n- Tình trạng thật: ",
                            "- Folder: {t}\n- Branch: {b}, from {o}\n- Real state: ")
                       .replace("{t}", row["worktree"]).replace("{b}", row["branch"]).replace("{o}", row["base_branch"])
                       + _state(work.get(name.lower()), pick))
            found = rules(row["worktree"])
            if found["text"]:
                out.append(pick("- Luật riêng của kho:\n", "- Rules of this repository:\n") + found["text"])
            learned = lessons(brain, name)
            if learned:
                out.append(pick("- Bài học đã ghi cho kho này:\n", "- Lessons kept for this repository:\n")
                           + "\n".join("  - " + line for line in learned))
        out.append(pick(
            "\nCách làm: chỉ sửa trong các thư mục trên. Tự chạy lệnh kiểm của kho trước khi xong. Sửa lỗi thì viết "
            "bài kiểm tái hiện lỗi trước. Không bỏ, nới hay xoá bài kiểm, không sửa file CI cho qua. Không tự git push, "
            "không tự gộp, không đổi địa chỉ kho: hết lượt, Naota tự kiểm, commit, đẩy, mở PR, theo dõi CI và gộp. "
            "Chủ bảo \"đẩy lên đi\" thì đọc Tình trạng thật ở trên mà trả lời; việc đẩy tự chạy sau lượt, đừng nói là "
            "không được phép, đừng bảo chủ gõ git, đừng sửa bừa mã để có cái mà đẩy.",
            "\nHow to work: change files only in the folders above. Run the repository's checks before you finish. For a "
            "bug, write the failing test first. Never drop, loosen or delete a test, never edit CI files to pass. Do not "
            "git push, merge or change the remote: after the turn Naota checks, commits, pushes, opens the PR, follows CI "
            "and merges. If the owner says \"push it\", answer from the real state above; pushing runs by itself after the "
            "turn. Never claim you are not allowed, never tell the owner to type git, never make up a change to trigger it."))
        return "\n".join(out)
    except Exception:
        return ""
