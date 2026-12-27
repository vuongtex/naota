"""What the owner sees and sets: the icon, the job panel, per repository settings, the numbers, the AI tool."""

from github_common import NAME_CHARS, HubError
from github_review import Reviewer

COMMAND_CHARS = 8191       # cmd on Windows takes no longer line (imposed floor: 2,000)
_SHOWN = ("full_name", "branch", "head_sha", "pr_number", "pr_url", "exec", "ci", "integ", "post_merge", "stuck_reason",
          "fix_rounds", "merge_block", "checks_summary", "gate", "updated_at")
_OFF = ("false", "0", "off", "no", "")


def _flag(value, default):
    if isinstance(value, bool) or value is None:
        return default if value is None else value
    if isinstance(value, (int, float, str)):
        return str(value).strip().lower() not in _OFF
    return default


def repo_settings(entry):
    """XD3. A ledger edited by hand never breaks it: an unreadable field counts as not set."""
    entry = entry if isinstance(entry, dict) else {}
    checks = entry.get("checks")
    if isinstance(checks, list):
        rows = [{"run": c} if isinstance(c, str) else c for c in checks]
        rows = [{"name": str(c.get("name") or c["run"].strip().split("\n")[0])[:NAME_CHARS], "run": c["run"]} for c in rows
                if isinstance(c, dict) and isinstance(c.get("run"), str) and c["run"].strip()]
        checks = rows if rows or not checks else None
    else:
        checks = None
    review = entry.get("review") if isinstance(entry.get("review"), dict) else {}
    provider = review.get("provider")
    return {"auto_merge": _flag(entry.get("auto_merge"), True), "checks": checks,
            "review": {"on": _flag(review.get("on"), False), "provider": provider if isinstance(provider, str) else ""}}


# ---- the check list as text: one command a line, a command of several lines shows each but the last with " \\" at
# its end. A shell's own line continuation looks the same, so saving compares with what was shown.

def _shown_lines(run):
    lines = str(run).split("\n")
    return [ln if (len(ln) - len(ln.rstrip("\\"))) % 2 else ln + " \\" for ln in lines[:-1]] + lines[-1:]


def commands_to_text(items):
    return "\n".join("\n".join(_shown_lines(item["run"])) for item in items)


def text_to_commands(text, known=()):
    """known: commands as they were shown. One that was not touched comes back exactly as it was, name included;
    in a changed one the untouched lines keep their meaning, and a new line ending in a backslash is one command on."""
    blocks, now, pool = [], [], list(known)
    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        now.append(line)
        if not (len(line) - len(line.rstrip("\\"))) % 2:
            blocks.append(now)
            now = []
    if now:
        blocks.append([*now[:-1], now[-1].rstrip("\\")])
    out = []
    for block in blocks:
        if not "\n".join(block).strip():
            continue
        same = next((k for k in pool if "\n".join(_shown_lines(k["run"])).strip() == "\n".join(block).strip()), None)
        if same:
            pool.remove(same)
            out.append(dict(same))
            continue
        meant = {}
        for item in sorted(known, key=lambda k: len(set(_shown_lines(k["run"])) & set(block))):       # the closest wins
            meant.update(zip(_shown_lines(item["run"])[:-1], str(item["run"]).split("\n")))
        run = "\n".join([*(meant.get(ln, ln) for ln in block[:-1]), block[-1]]).strip("\n")
        out.append({"name": run.strip().split("\n")[0][:NAME_CHARS], "run": run})
    return out


# ---- the icon

def _one_state(row, reviewing=False):
    """(state, sub) of one repository; state "" when it has no job."""
    ci, exec_, gate = row["ci"], row["exec"], row["gate"]
    if row["integ"] == "merged":
        return "merged", ""
    if exec_ == "stuck":
        return "broken", "stuck"
    if row["integ"] in ("conflict", "merge_failed") or gate.get("ship_failed"):
        return "broken", ""
    if exec_ == "running" or (reviewing and row["pr_number"]):
        return "working", ""
    if not row["pr_number"]:
        return "", ""
    if ci in ("red", "cancelled"):
        return "broken", ""
    if row["integ"] == "ready" or ci in ("green", "no_ci"):
        waits = Reviewer.open_findings(row) or row["merge_block"]
        return "ready", "waiting_review" if waits else ""
    return "working", "waiting_ci"


def icon_of(rows, reviewing=lambda row: False):
    """The worst state wins: broken, working, ready, merged. None when no repository has a job."""
    states = [(*_one_state(r, reviewing(r)), r) for r in rows]
    states = [s for s in states if s[0]]
    for state in ("broken", "working", "ready", "merged"):
        subs = [s[1] for s in states if s[0] == state]
        if subs:
            return {"state": state, "running": sum(s[0] == "working" for s in states),
                    "sub": next((s for s in subs if s), ""),
                    "merged_warning": any(r["post_merge"] == "red" for _s, _u, r in states)}
    return None


class Panel:
    def __init__(self, jobs, desk, reviewer, suggest, pick):
        self.jobs, self.desk, self.reviewer, self._suggest, self._pick = jobs, desk, reviewer, suggest, pick

    def _icon(self, rows):
        return icon_of(rows, lambda r: self.reviewer.is_reviewing(r["sid"], r["full_name"]))

    def icons(self, sids):
        groups = {}
        for row in self.jobs.store.rows([s for s in sids if s]):
            groups.setdefault(row["sid"], []).append(row)
        icons = {sid: self._icon(rows) for sid, rows in groups.items()}
        return {sid: icon for sid, icon in icons.items() if icon}

    @staticmethod
    def shown(row):
        return {k: row[k] for k in _SHOWN}

    def session(self, sid):
        """XD4."""
        rows, work = self.jobs.store.rows(sid), []
        for row in rows:
            name, entry = row["full_name"], self.desk.entry(row["brain"], row["full_name"])
            work.append({**self.shown(row), "merging": self.jobs.is_merging(sid, name),
                         "reviewing": self.reviewer.is_reviewing(sid, name),
                         "review_open": self.reviewer.open_findings(row) if row["integ"] != "merged" else [],
                         "review_on": repo_settings(entry)["review"]["on"]})
        empty = {"state": "", "running": 0, "sub": "", "merged_warning": False}
        return {"icon": self._icon(rows) or empty, "work": work, "queue": self.jobs.queue_list(sid)}

    # ---- settings of a repository

    def _entry(self, brain, name):
        entry = self.desk.entry(brain, name)
        if not entry:
            raise HubError(self._pick("Bộ não này không có kho ", "This brain has no repository ") + str(name))
        return entry

    def checks(self, brain, name):
        entry = self._entry(brain, name)
        saved, found = repo_settings(entry)["checks"], self._suggest(str(entry.get("path") or ""))
        return {"full_name": entry["full_name"], "custom": saved is not None,
                "checks": found if saved is None else saved, "suggested": found}

    def save_checks(self, brain, name, commands="", reset=False):
        before = self.checks(brain, name)
        if reset:
            self.desk.set_setting(brain, name, "checks", None)
            return self.checks(brain, name)
        items = text_to_commands(commands, [*before["checks"], *before["suggested"]])
        if any(len(i["run"]) > COMMAND_CHARS for i in items):
            raise HubError(self._pick("Mỗi lệnh tối đa {b} ký tự.", "A command has at most {b} characters.")
                           .replace("{b}", str(COMMAND_CHARS)))
        self.desk.set_setting(brain, name, "checks", items)
        return self.checks(brain, name)

    def save_auto_merge(self, brain, name, on):
        entry = self.desk.set_setting(brain, name, "auto_merge", bool(on))
        self._recheck(brain, name)
        return {"full_name": entry["full_name"], "auto_merge": repo_settings(entry)["auto_merge"]}

    def save_review(self, brain, name, on, provider=""):
        entry = self.desk.set_setting(brain, name, "review", {"on": bool(on), "provider": str(provider or "").strip()[:NAME_CHARS]})
        return {"full_name": entry["full_name"], "review": repo_settings(entry)["review"]}

    def _recheck(self, brain, name):
        """Merging switched back on: green jobs that waited for it go on now."""
        for row in self.jobs.store.every("full_name=? COLLATE NOCASE AND integ='ready'", (name,)):
            if self.desk.book.same(row["brain"], brain):
                self.jobs.recheck(row["sid"], row["full_name"])

    def metrics(self, name=""):
        groups = {}
        for row in self.jobs.store.metrics(name or ""):
            groups.setdefault((row["engine"] or "", row["model"] or ""), []).append(row)
        out = []
        for (engine, model), rows in groups.items():
            count = len(rows)
            out.append({"engine": engine, "model": model, "jobs": count,
                        "first_push_green_pct": round(100 * sum(bool(r["first_push_green"]) for r in rows) / count),
                        "avg_fix_rounds": round(sum(r["fix_rounds"] or 0 for r in rows) / count, 1),
                        "review_findings": sum(r["review_findings"] or 0 for r in rows),
                        "avg_minutes": round(sum(r["seconds"] or 0 for r in rows) / count / 60, 1)})
        return sorted(out, key=lambda r: -r["jobs"])


TOOL_NAME, TOOL_MODE = "naota_github", "safe"
TOOL_TEXT = """GitHub work of THIS web chat, when a repository is attached to it. Naota itself checks, commits, pushes, opens the PR, follows CI and merges after each turn: never git push or merge yourself, and never promise "I will tell you when it is done", messages arrive by themselves.
op:
- status: where every repository stands, open review findings, lined up jobs with their id.
- next (text): line up one more job for after the merge. Only a job the owner asked for, in their words. Never your own ideas.
- cancel (id): drop a lined up job.
- review (repo, provider): another model reads the change. Only when the owner asks for it.
- review_skip (repo): the owner said to ignore the findings. Drops them; Naota merges if nothing else needs the owner. Never decide this yourself.
- rerun (repo): run failed CI again, for a broken CI machine or a flaky test the owner names. Not a way around a real failure.
If the owner says to fix the findings, fix them right here in this turn.
repo: full or short name; leave it out when only one PR is open. If the answer asks which repository, ask the owner."""
TOOL_PARAMS = {"type": "object", "required": ["op"], "properties": {
    "op": {"type": "string", "enum": ["status", "next", "cancel", "review", "review_skip", "rerun"]},
    "repo": {"type": "string"}, "provider": {"type": "string"}, "text": {"type": "string"}, "id": {"type": "integer"},
    "chat_id": {"type": "string", "description": "web:<chat id>; normally left out"}}}


class ChatTool:
    """running(brain) lists the chat ids with a turn under way; session(id) says which brain a chat belongs to."""

    def __init__(self, jobs, desk, reviewer, running, session, pick):
        self.jobs, self.desk, self.reviewer, self._pick = jobs, desk, reviewer, pick
        self._running, self._session = running, session

    def _usage(self):
        return self._pick("Công cụ này chỉ dùng trong cuộc chat web có gắn kho GitHub. Gắn kho ở dấu cộng của khung chat, "
                          "hoặc truyền chat_id dạng web:<mã cuộc>.",
                          "This tool works only in a web chat with a GitHub repository attached. Attach one from the plus "
                          "menu, or pass chat_id as web:<chat id>.")

    def _sid(self, brain, chat_id):
        live = [str(s) for s in self._running(brain) or []]
        if chat_id:
            sid = str(chat_id)[4:] if str(chat_id).startswith("web:") else ""
            if not sid or (live and sid not in live):
                raise HubError(self._usage())
        elif len(live) == 1:
            sid = live[0]
        else:
            raise HubError(self._usage())
        try:
            home = (self._session(sid) or {}).get("brain")
        except Exception:
            home = ""
        if not (self.desk.book.same(home, brain) if home else sid in live):      # the chat of another brain
            raise HubError(self._usage())
        if not self.desk.session_repos(sid, brain):
            raise HubError(self._usage())
        return sid

    def _repo(self, sid, wanted):
        """The row meant by a full or short name; asks back when it is not clear."""
        rows = self.jobs.store.rows(sid)
        wanted = str(wanted or "").strip().lower()
        pulls = [r for r in rows if r["pr_number"]]
        live = [r for r in pulls if r["integ"] != "merged"]
        if wanted:
            named = [r for r in rows if wanted in (r["full_name"].lower(), r["full_name"].lower().split("/")[-1])]
            with_pull = [r for r in named if r["pr_number"]]
            if len(with_pull) == 1:
                return with_pull[0]
            if not with_pull:
                raise HubError(self._pick("Kho {n} không có PR nào trong cuộc này.", "{n} has no pull request in this chat.")
                               .replace("{n}", wanted))
            live = with_pull
        if len(live) == 1:
            return live[0]
        if not live:
            raise HubError(self._pick("Cuộc này không có PR nào đang mở.", "This chat has no open pull request."))
        raise HubError(self._pick("Có nhiều PR, hỏi lại chủ là kho nào: ", "Several pull requests, ask the owner which: ")
                       + ", ".join(r["full_name"] for r in live))

    async def run(self, brain, op="", repo="", provider="", text="", id=0, chat_id=""):
        """The answer for the AI, always text."""
        pick, jobs = self._pick, self.jobs
        try:
            sid = await jobs._run(self._sid, brain, chat_id)
            if op == "status":
                return await jobs.ledger(self._status, sid)
            if op == "next":
                item = await jobs.ledger(jobs.queue_add, sid, text)
                return pick("Đã xếp việc kế số {i}. Naota tự làm khi mọi PR của cuộc đã gộp.",
                            "Lined up as job {i}. Naota starts it once every PR of this chat is merged.").replace("{i}", str(item))
            if op == "cancel":
                return pick("Đã bỏ việc kế.", "Dropped.") if await jobs.ledger(jobs.queue_cancel, sid, id) else pick(
                    "Không bỏ được: việc này đã bắt đầu, đã bỏ, hoặc không có.", "Not dropped: it has started, is gone, or never was.")
            if op not in ("review", "review_skip", "rerun"):
                return pick("op phải là một trong: ", "op must be one of: ") + ", ".join(TOOL_PARAMS["properties"]["op"]["enum"])
            name = (await jobs.ledger(self._repo, sid, repo))["full_name"]
            if op == "review":
                out = await self.reviewer.start(sid, name, provider)
                return pick("{r} đang đọc phần thay đổi của {n}. Kết quả tự hiện trong chat.",
                            "{r} is reading the change of {n}. The result appears in the chat by itself.").replace(
                                "{r}", out["reviewer"]).replace("{n}", name)
            if op == "review_skip":
                return f"{name}: " + await self.reviewer.let_go(sid, name)
            _row, names = await jobs.rerun_now(sid, name)
            return pick("Đang chạy lại CI của {n}: ", "Running CI of {n} again: ").replace("{n}", name) + ", ".join(names)
        except (HubError, ValueError) as exc:
            return str(exc)

    def _status(self, sid):
        lines = []
        for row in self.jobs.store.rows(sid):
            merged, gate = row["integ"] == "merged", row["gate"]
            bits = [f"branch={row['branch'] or '-'}", f"merge={row['integ'] or 'no_pr'}"]
            bits += [] if merged else [f"ci={row['ci'] or 'none'}", f"exec={row['exec'] or 'idle'}"]
            if row["pr_url"]:
                bits.append(row["pr_url"])
            if row["post_merge"] == "red":
                bits.append(self._pick("kiểm sau gộp đỏ", "checks after the merge are red"))
            if row["stuck_reason"]:
                bits.append(self._pick("đang kẹt: ", "stuck: ") + row["stuck_reason"])
            if self.reviewer.is_reviewing(sid, row["full_name"]):
                bits.append(self._pick("đang duyệt chéo", "being reviewed"))
            if gate.get("ship_failed"):
                bits.append(self._pick("lần đẩy gần nhất hỏng, Naota tự thử lại", "last push failed, Naota retries"))
            lines.append(f"{row['full_name']}: " + ", ".join(bits))
            if not merged:
                lines += [f"  - {f.get('file')}:{f.get('line')}: {f.get('problem')} ({f.get('scenario')})"
                          for f in self.reviewer.open_findings(row)]
        lines += [self._pick("Việc kế ", "Next job ") + str(q["id"]) + ": " + " ".join(q["text"].split())
                  for q in self.jobs.queue_list(sid)]
        return "\n".join(lines) or self._pick("Kho đã gắn nhưng chưa có việc GitHub nào.", "Attached, no GitHub job yet.")
