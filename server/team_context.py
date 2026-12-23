"""What an assistant gets to read in one turn. Only this team's data, in a bounded number of reads."""

import re

import team_prompts as prompts
from team_directives import ANYWHERE, LEADER_ROLES
from team_kit import log, one_line
from team_plan import result_for_next, shorten, split_intent

HISTORY = 20
HISTORY_CHARS, MESSAGE_MAX, MESSAGE_MIN = 24000, 6000, 600
PINS, PIN_CHARS = 20, 1000
DIGEST_CHARS = 6000
FEEDBACK_DAYS, FEEDBACK_EACH = 30, 5
SKILL_MARK = re.compile(r"\[SKILL:\s*([\w-]+)")
KIND_NAMES = {"plan": "lập kế hoạch", "work": "làm một phần", "help": "giúp đồng đội", "synthesize": "gộp kết quả"}


class ContextBuilder:
    def __init__(self, kit):
        self.kit, self.ports = kit, kit.ports

    def build(self, team, agent, members, request, authority_id):
        """(system text, prompt, ids of peer notes shown). Runs on a pool thread."""
        self_key, self.team = agent["key"], team
        fixed = [agent.get("system_prompt") or "", self._team_card(team, members),
                 prompts.fixed_rules(request.with_tools, ANYWHERE if self.ports.judge else ANYWHERE[:2])]
        shown_feedback, delivered = set(), []
        inputs = self._part("inputs", self._inputs, request) or ("", [])
        sections = [
            self._part("documents", lambda: titled("TÀI LIỆU CỦA TEAM", self._optional("documents", team["id"], request.with_tools))),
            self._part("pins", self._pins, team),
            self._part("feedback", self._feedback, team, self_key, shown_feedback),
            self._part("digest", self._digest, team, request, shown_feedback),
            self._part("history", self._history, team, self_key, set(inputs[1]) | set(request.message_ids)),
            self._part("lessons", lambda: titled("BÀI HỌC RIÊNG CHO TEAM NÀY", self._optional("team_lessons", self_key, team["id"]))),
            self._part("notes", self._peer_notes, team, self_key, delivered),
            self._part("skills", self._skills, team, request),
            self._part("recall", lambda: titled("ĐIỀU ĐÃ NHỚ CÓ LIÊN QUAN", self._optional("recall", self_key, recall_words(request)))),
            self._part("authority", self._authority, team, request, authority_id),
            self._part("job", self._job, team, request),
            inputs[0],
            self._part("asked", self._asked, request),
            "## LƯỢT NÀY\n" + (request.instruction() if callable(request.instruction) else request.instruction),
        ]
        return "\n\n".join(p for p in fixed if p), "\n\n".join(s for s in sections if s), delivered

    def _part(self, name, fn, *args):
        try:
            return fn(*args)
        except Exception as exc:  # a broken section must not cost the turn
            log.warning("team context %s failed: %s", name, exc)
            return None

    def _optional(self, method, *args):
        return self.kit.quiet("context", method, *args) or ""

    def _who(self, message):
        kind = message.get("author_kind")
        return "CHỦ" if kind == "owner" else "Hệ thống" if kind == "system" else self.kit.name_or_gone(message.get("author_ref"))

    def _team_card(self, team, members):
        lines = [f"## TEAM {team.get('name') or ''}".rstrip()]
        if team.get("description"):
            lines.append(one_line(team["description"], 1000))
        lines.append("Thành viên (tên, khoá dùng trong khối lệnh):")
        for member in members:
            key = member["agent_key"]
            lead = ", trưởng nhóm" if key == team.get("leader_key") else ""
            lines.append(f"- {self.kit.name_or_gone(key)} ({key}){lead}")
        return "\n".join(lines)

    # what happened

    def _pins(self, team):
        pins = self.ports.sessions.pinned(team["session_id"], PINS)
        return titled("QUYẾT ĐỊNH CHỦ ĐÃ GHIM (vẫn còn hiệu lực)", "\n".join(
            f"- #{m['id']} {self._who(m)}: {one_line(m['content'], PIN_CHARS)}" for m in pins))

    def _history(self, team, self_key, elsewhere):
        recent = self.ports.sessions.page(team["session_id"], limit=HISTORY)
        mine = [m["id"] for m in recent if m.get("author_ref") == self_key]
        last = self.ports.sessions.last_by(team["session_id"], self_key) if not mine else None
        seen = max(mine) if mine else (last or {}).get("id") or 0
        shown = [m for m in recent if m["id"] not in elsewhere]
        left, lines = HISTORY_CHARS, []
        for index, message in enumerate(reversed(shown)):
            older = len(shown) - index - 1
            room = min(MESSAGE_MAX, max(MESSAGE_MIN, left - MESSAGE_MIN * older))
            body = shorten(message.get("content") or "", room * 2 // 3 - 60, room // 3, f"[Đã rút ngắn, bản đầy đủ ở tin #{message['id']}]")
            left -= len(body)
            who = "BẠN" if message.get("author_ref") == self_key else self._who(message)
            fresh = " (mới)" if message["id"] > seen else ""
            lines.append(f"#{message['id']} {who}{fresh}: {body}")
        return titled("CÁC TIN GẦN NHẤT, cũ trước", "\n".join(reversed(lines)))

    def _digest(self, team, request, shown_feedback):
        total = self.ports.sessions.count(team["session_id"])
        if total <= HISTORY:
            return ""
        jobs, texts = self.ports.jobs, []
        opened = [t for t in jobs.unfinished(team["id"], 5) if t["id"] != request.task_id]
        lines = []
        for task in opened:
            original, changes = split_intent(task.get("intent"))
            line = f"- {task['title']} [{task['status']}] Yêu cầu gốc: {one_line(original, 400)}"
            if changes:
                line += f" | Đã sửa {len(changes)} lần, lần cuối: {one_line(changes[-1], 200)}"
            if task.get("block_reason"):
                line += f" | Đang kẹt: {one_line(task['block_reason'], 200)}"
            lines.append(line)
        texts.append(titled("Việc đang mở", "\n".join(lines), "### "))
        ended = jobs.ended(team["id"], 3)
        texts.append(titled("Việc vừa xong", "\n".join(f"- {t['title']}: {one_line(t.get('result'), 400)}" for t in ended), "### "))
        texts.append(titled("Kết quả gần nhất", self._part("credit", self._last_result, ended[:1]), "### "))
        unseen = []
        for item in self.kit.quiet("feedback", "unseen", team["id"], 5) or []:
            if item["id"] not in shown_feedback:
                shown_feedback.add(item["id"])
                unseen.append(self._feedback_line(item))
        texts.append(titled("Góp ý của chủ chưa ai xem", "\n".join(unseen), "### "))
        body = f"{prompts.DIGEST} Còn {total - HISTORY} tin cũ hơn phần dưới đây."
        for text in texts:
            if text and len(body) + len(text) + 1 <= DIGEST_CHARS:
                body += "\n" + text
        return titled("CHUYỆN TRƯỚC ĐÓ", body)

    def _last_result(self, ended):
        steps = self.steps_of(ended[0]["id"]) if ended else []
        done = [s for s in steps if s["applied"] and s["result_msg_id"]]
        if not done:
            return ""
        final = done[-1]
        sources = {s["result_msg_id"]: s["agent_key"] for s in done if s["result_msg_id"] in final["input_refs"]}
        line = f"- #{final['result_msg_id']} do {self.kit.name_or_gone(final['agent_key'])} làm"
        if sources:
            line += " từ phần của " + ", ".join(sorted({self.kit.name_or_gone(k) for k in sources.values()}))
        credit = self._optional("credit", final["result_msg_id"])
        return line + (f". Ghi nhận: {one_line(credit, 400)}" if credit else "")

    steps_of = staticmethod(lambda task_id: [])  # the job side plugs its store in here

    # how the owner and teammates see me

    def _feedback_line(self, item):
        parts = [f"về tin #{item.get('message_id')} \"{one_line(item.get('excerpt'), 120)}\":", one_line(item.get("value"), 40),
                 one_line("; ".join(item.get("reasons") or ()), 200), one_line(item.get("comment"), 500)]
        return "- " + " ".join(p for p in parts if p)

    def _feedback(self, team, self_key, shown):
        since = self.kit.now() - FEEDBACK_DAYS * 86400
        items = self.kit.quiet("feedback", "about", team["id"], self_key, since) or []
        items = sorted(items, key=lambda i: i.get("at") or 0, reverse=True)
        owner = [i for i in items if i.get("by") == "owner"][:FEEDBACK_EACH]
        peers = [i for i in items if i.get("by") != "owner" and (i.get("comment") or i.get("reasons"))][:FEEDBACK_EACH]
        shown.update(i["id"] for i in owner + peers)
        text = "\n".join(filter(None, (
            titled("Của chủ", "\n".join(self._feedback_line(i) for i in owner), "### "),
            titled("Của đồng đội", "\n".join(f"{self._feedback_line(i)} ({self.kit.name_or_gone(i.get('by'))})" for i in peers), "### "))))
        return titled("NGƯỜI KHÁC THẤY BẠN LÀM THẾ NÀO", text and f"{prompts.FEEDBACK}\n{text}")

    def _peer_notes(self, team, self_key, delivered):
        text, ids = self._optional("peer_notes", self_key, team["id"]) or ("", [])
        if text:
            delivered.extend(ids)
        return titled("GÓP Ý ĐỒNG ĐỘI MỚI GỬI BẠN", text)

    # what to use

    def _skills(self, team, request):
        names = list(dict.fromkeys(SKILL_MARK.findall(request.query)))
        found = []
        for name in names[:HISTORY]:
            text = self._optional("skill", team["id"], name)
            if text:
                found.append(f"### {name}\n{text}")
            if len(found) == 3:
                break
        return titled("KỸ NĂNG CHỦ GỌI TÊN", "\n\n".join(found))

    def _authority(self, team, request, authority_id):
        if authority_id is None or request.role not in LEADER_ROLES:
            return ""
        return titled("QUYỀN TỰ QUYẾT CỦA BẠN", self.kit.quiet("leader_ops", "describe", team["id"], authority_id))

    # what I am here for

    def _job(self, team, request):
        task = request.task
        if not task:
            return ""
        lines = [f"## VIỆC {task['title']} (bản {task.get('team_rev') or 1})", "Toàn văn yêu cầu:", task.get("intent") or ""]
        step = request.step
        if step:
            lines.append(f"Bước của bạn: {KIND_NAMES.get(step['kind'], step['kind'])}.")
            brief = step.get("brief") or ""
            if brief and not (task.get("intent") or "").startswith(brief):
                lines.append(f"Phần việc:\n{brief}")
        return "\n".join(lines)

    def _inputs(self, request):
        refs = (request.step or {}).get("input_refs") or []
        found = self.ports.sessions.many(refs) if refs else []
        lines = [f"### Tin #{m['id']} của {self._who(m)}\n{result_for_next(m)}" for m in sorted(found, key=lambda m: m["id"])
                 if not (m.get("author_kind") == "owner" and (m.get("content") or "") in ((request.task or {}).get("intent") or ""))]
        return titled("ĐẦU VÀO CỦA BƯỚC", "\n".join(lines)), [m["id"] for m in found]

    def _asked(self, request):
        if not request.message_ids:
            return ""
        found = {m["id"]: m for m in self.ports.sessions.many(request.message_ids)}
        return titled("TIN CẦN ĐÁP", "\n".join(
            f"#{mid} {self._who(found[mid])}: {found[mid]['content']}" for mid in request.message_ids if mid in found))


def recall_words(request):
    """What to look up in the assistant's memories. The brief goes before the request so a long request cannot push it out."""
    task, step = request.task, request.step
    if not task or not step:
        return request.query[:MESSAGE_MAX]
    title, intent, brief = task.get("title") or "", task.get("intent") or "", step.get("brief") or ""
    return "\n".join(p for p in (title, "" if intent.startswith(brief) else brief, intent) if p)[:MESSAGE_MAX]


def titled(title, body, mark="## "):
    """A heading only when there is something under it."""
    return f"{mark}{title}\n{body}" if body and str(body).strip() else ""
