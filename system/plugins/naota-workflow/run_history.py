"""naota_workflow: lets the chatting AI read past workflow runs. Read only."""
import asyncio
import logging
import time
from datetime import datetime, tzinfo
from typing import Any, Callable

MAX_CHARS = 7999   # API engines cut tool results at 8,000
DEFAULT_RUNS = 10  # imposed by H7: what owners get today when they give no limit
MAX_RUNS = 30      # a month of a daily workflow, one or two sentences each
MIN_FIELD = 80     # below this a step's text no longer says what it was about
NAME_CHARS = 60    # one odd name must not eat the reply


# Written out by hand, with no annotations in class or module bodies: the app only snapshots functions found in this text.
class Ports:
    def __init__(self,
                 list_runs: Callable[[str, str, int], list[dict]],  # brain, slug ("" is all), how many: newest short records
                 get_run: Callable[[str], dict | None],             # id: one full record
                 timezone: Callable[[], tzinfo],                    # the owner's, not the server's
                 language: Callable[[], str],                       # "vi" or "en", asked at reply time
                 brain_of: Callable[[Any], str] | None = None,      # vault_root -> value in run["brain"]; None: str
                 now: Callable[[], float] | None = None):           # None: the machine's clock
        self.list_runs, self.get_run, self.timezone, self.language = list_runs, get_run, timezone, language
        self.brain_of = str if brain_of is None else brain_of
        self.now = time.time if now is None else now


_ports = None  # a Ports once connect() has run


def connect(ports: Ports) -> None:
    global _ports
    _ports = ports


UNWIRED = "ERROR: Lịch sử quy trình chưa được nối. / Workflow history is not connected yet."
VI = {
    "cut": " [cắt {n} ký tự]", "empty": "(trống)", "date": "%d/%m/%Y %H:%M",
    "broken": "ERROR: Không đọc được lịch sử quy trình ({why}).",
    "no_brain": "ERROR: Không biết đang ở bộ não nào nên không xem được lịch sử quy trình.",
    "bad_op": "ERROR: Không có thao tác '{op}'. Chỉ có runs (danh sách) và show (xem một lần).",
    "need_id": "ERROR: Cần mã của lần chạy. Gọi op=runs để lấy mã.", "none": "Bộ não này chưa có lần chạy quy trình nào.",
    "no_id": "ERROR: Không có lần chạy nào mang mã '{id}' trong bộ não này. Gọi op=runs để lấy mã đúng.",
    "none_slug": "Chưa có lần chạy nào của quy trình '{slug}'. Gọi op=runs không kèm slug để xem các tên đã chạy.",
    "runs": "{n} lần chạy gần nhất, mới trước. Bây giờ là {now}, theo giờ của chủ.",
    "more": "Còn lần cũ hơn chưa hiện. Mỗi lần gọi xem được nhiều nhất {max} lần.",
    "row": "{i}. {at} | {name} (slug: {slug}) | {status} | chạy từ: {source} | mã: {id}",
    "not_started": "chưa bắt đầu", "not_finished": "chưa xong", "ok": "soi đạt", "bad": "soi chưa đạt", "unchecked": "không soi",
    "head": "{name} (slug: {slug})\nTình trạng: {status}\nChạy từ: {source}\nBắt đầu: {start}\nKết thúc: {end}\nMã: {id}",
    "input": "Đề bài", "output": "Kết quả", "final": "Kết quả cuối", "error": "Lỗi", "task": "Lời giao",
    "steps": "Các bước đã ghi: {n}", "step": "Bước {n} | {agent} | {check}",
    "hidden": "Còn {n} bước không hiện vì quá dài, trong đó {bad} bước lỗi hoặc soi chưa đạt."}
EN = {
    "cut": " [{n} characters cut]", "empty": "(empty)", "date": "%Y-%m-%d %H:%M",
    "broken": "ERROR: Could not read the workflow history ({why}).",
    "no_brain": "ERROR: The current brain is unknown, so its workflow history cannot be read.",
    "bad_op": "ERROR: There is no operation '{op}'. Use runs (the list) or show (one run).",
    "need_id": "ERROR: A run id is needed. Call op=runs to get one.", "none": "No workflow has run in this brain yet.",
    "no_id": "ERROR: This brain has no run with id '{id}'. Call op=runs to get the right id.",
    "none_slug": "Workflow '{slug}' has no runs yet. Call op=runs without slug to see which ones ran.",
    "runs": "Latest runs, newest first: {n}. It is now {now}, owner's time.",
    "more": "Older runs exist but are not shown. One call shows at most {max}.",
    "row": "{i}. {at} | {name} (slug: {slug}) | {status} | started from: {source} | id: {id}",
    "not_started": "not started", "not_finished": "not finished", "ok": "check passed", "bad": "check failed", "unchecked": "not checked",
    "head": "{name} (slug: {slug})\nStatus: {status}\nStarted from: {source}\nStarted: {start}\nFinished: {end}\nId: {id}",
    "input": "Request", "output": "Result", "final": "Final result", "error": "Error", "task": "Task given",
    "steps": "Steps recorded: {n}", "step": "Step {n} | {agent} | {check}",
    "hidden": "Steps left out for length: {n}, of which failed or not passing the check: {bad}."}


def share(needs: list[int], room: int) -> list[int]:
    """Split room evenly; short texts take what they need and leave the rest to long ones."""
    widths = [0] * len(needs)
    for done, i in enumerate(sorted(range(len(needs)), key=needs.__getitem__)):
        widths[i] = min(needs[i], max(room, 0) // (len(needs) - done))
        room -= widths[i]
    return widths


def cost(block: tuple, limit: int = 10**9) -> int:
    """Length of a step's text when each field is cut to limit."""
    return len(block[0]) + sum(len(label) + min(len(text), limit) for label, text in block[1])


class Reply:
    def __init__(self, ports: Ports):
        self.words = EN if str(ports.language() or "").lower().startswith("en") else VI
        self.zone = ports.timezone()

    def say(self, key: str, **values) -> str:
        return self.words[key].format(**values)

    def clip(self, value: Any, width: int = NAME_CHARS) -> str:
        text = str(value or "").strip()
        if len(text) <= width:
            return text
        keep = max(0, width - len(self.say("cut", n=len(text))))
        return text[:keep] + self.say("cut", n=len(text) - keep)

    def when(self, seconds: Any, missing: str) -> str:
        return datetime.fromtimestamp(seconds, self.zone).strftime(self.say("date")) if seconds else self.say(missing)

    def about(self, run: dict) -> dict:
        label, code = self.clip(run.get("nhan")), self.clip(run.get("status"))
        both = f"{label} ({code})" if label and code and label != code else label or code
        return {"name": self.clip(run.get("name") or run.get("slug")), "slug": self.clip(run.get("slug")),
                "status": both, "source": self.clip(run.get("source")) or self.say("empty"), "id": run.get("id")}

    def runs(self, rows: list[dict], more: bool, now: float) -> str:
        top = self.say("runs", n=len(rows), now=self.when(now, "empty"))
        end = "\n\n" + self.say("more", max=MAX_RUNS) if more else ""
        heads, texts = [], []
        for i, run in enumerate(rows, 1):
            kind = "error" if run.get("error") else "output"
            text = run.get("error") or run.get("output_tom_tat") or run.get("output") or self.say("empty")
            line = self.say("row", i=i, at=self.when(run.get("started_at"), "not_started"), **self.about(run))
            heads.append(f"\n\n{line}\n{self.say(kind)}: ")
            texts.append(" ".join(str(text).split()))
        widths = share([len(t) for t in texts], MAX_CHARS - len(top) - len(end) - sum(map(len, heads)))
        return top + "".join(h + self.clip(t, w) for h, t, w in zip(heads, texts, widths)) + end

    def show(self, run: dict) -> str:
        head = self.say("head", start=self.when(run.get("started_at"), "not_started"),
                        end=self.when(run.get("finished_at"), "not_finished"), **self.about(run))
        steps = run.get("steps") or []
        titles = [f"\n\n{self.say('input')}:\n", f"\n\n{self.say('error')}:\n", f"\n\n{self.say('final')}:\n"]
        brief, error, final = (str(run.get(k) or "").strip() for k in ("input", "error", "output"))
        brief, final = brief or self.say("empty"), final or self.say("empty")
        count = "\n\n" + self.say("steps", n=len(steps))
        room = MAX_CHARS - len(head) - len(count) - sum(map(len, titles))
        blocks = [self.step_parts(s, n) for n, s in enumerate(steps)]
        steps_need = sum(cost(b) for b in blocks)
        # The final result is served first, but a third stays for "which step broke?".
        final = self.clip(final, room - min(len(brief) + len(error) + steps_need, room // 3))
        room -= len(final)
        widths = share([len(brief), len(error)], room - min(steps_need, room * 2 // 3))
        brief, error = self.clip(brief, widths[0]), self.clip(error, widths[1])
        listed = self.steps(steps, blocks, room - len(brief) - len(error))
        return head + titles[0] + brief + count + listed + (titles[1] + error if error else "") + titles[2] + final

    def step_parts(self, step: dict, position: int) -> tuple[str, list[tuple[str, str]]]:
        verdict = step.get("verified")
        check = "unchecked" if verdict in (None, "") else "ok" if verdict else "bad"
        title = self.say("step", n=step.get("i", position) + 1,
                         agent=self.clip(step.get("agent")) or self.say("empty"), check=self.say(check))
        fields = [(f"\n  {self.say(k)}: ", str(step.get(k) or "").strip() or self.say("empty"))
                  for k in ("task", "output", "error") if k != "error" or step.get(k)]
        return "\n\n" + title, fields

    def steps(self, steps: list[dict], blocks: list[tuple], room: int) -> str:
        bad = {n for n, s in enumerate(steps) if s.get("error") or s.get("verified") not in (None, "", True)}
        shown = set(range(len(steps)))
        if sum(cost(b, MIN_FIELD) for b in blocks) > room:
            room -= len("\n\n" + self.say("hidden", n=len(steps), bad=len(steps)))
            shown, used = set(), 0
            # Earliest failure first (often the root cause), then the latest steps.
            for n in sorted(range(len(steps)), key=lambda n: (0, n) if n in bad else (1, -n)):
                used += cost(blocks[n], MIN_FIELD)
                if used > room:
                    break
                shown.add(n)
        picked = [blocks[n] for n in sorted(shown)]
        widths = iter(share([len(text) for _, fields in picked for _, text in fields],
                            room - sum(cost(b, 0) for b in picked)))
        text = "".join(title + "".join(label + self.clip(value, next(widths)) for label, value in fields)
                       for title, fields in picked)
        gone = len(steps) - len(shown)
        return text + ("\n\n" + self.say("hidden", n=gone, bad=len(bad - shown)) if gone else "")


def wanted(limit: Any) -> int:
    try:
        number = int(limit)
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_RUNS
    return min(number, MAX_RUNS) if number > 0 else DEFAULT_RUNS


async def naota_workflow(args: dict, ctx: Any) -> str:
    ports, args = _ports, args or {}
    if ports is None:
        return UNWIRED
    reply = Reply(ports)
    op, slug, run_id = (str(args.get(k) or "").strip() for k in ("op", "slug", "id"))
    if op not in ("runs", "show"):
        return reply.say("bad_op", op=reply.clip(op))
    if op == "show" and not run_id:
        return reply.say("need_id")
    root = getattr(ctx, "vault_root", None)
    brain = ports.brain_of(root) if root else ""
    if not brain:
        return reply.say("no_brain")
    try:  # the store may read disk, so keep it off the event loop
        if op == "show":
            run = await asyncio.to_thread(ports.get_run, run_id)
            text = reply.show(run) if run and run.get("brain") == brain else reply.say("no_id", id=reply.clip(run_id))
        else:
            limit = wanted(args.get("limit"))
            rows = await asyncio.to_thread(ports.list_runs, brain, slug, limit + 1)
            rows = sorted(rows, key=lambda r: r.get("started_at") or float("inf"), reverse=True)
            text = (reply.runs(rows[:limit], len(rows) > limit, ports.now()) if rows
                    else reply.say("none_slug" if slug else "none", slug=reply.clip(slug)))
    except Exception as problem:
        logging.getLogger(__name__).exception("workflow history failed")
        return reply.say("broken", why=type(problem).__name__)
    return reply.clip(text, MAX_CHARS)


def register(ctx: Any) -> None:
    ctx.register_tool(
        "naota_workflow",
        "Look back at workflow runs of the current brain: what ran, how far it got, which step failed, what it "
        "produced, what is waiting for approval. op=runs lists recent runs (optional slug, limit); op=show gives "
        "one run by id. Read only: to start a workflow use naota_task with wf:<name>, or the Cộng sự page.",
        naota_workflow,
        schema={"type": "object", "required": ["op"], "properties": {
            "op": {"type": "string", "enum": ["runs", "show"]},
            "slug": {"type": "string", "description": "runs: only this workflow"},
            "limit": {"type": "integer", "description": f"runs: how many, default {DEFAULT_RUNS}, at most {MAX_RUNS}"},
            "id": {"type": "string", "description": "show: the run id taken from op=runs"}}},
        min_mode="readonly", emoji="🧾")
