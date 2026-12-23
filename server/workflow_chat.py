"""Chat box of one workflow: run the message or talk about it, then follow the run.

Pure standard library. Nothing here reads files, calls a model or knows the host app:
the caller passes in the language picker, the frame sender and the event stream.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import AsyncIterable, Awaitable, Callable, Sequence
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

Pick = Callable[[str, str], str]  # (vietnamese, english) -> the one the owner reads
Send = Callable[[dict], Awaitable[object]]

# Room for a long blog post, the longest thing an owner asks to touch up.
PREVIOUS_LIMIT = 8000


# --- Which chat is this -----------------------------------------------------

@dataclass(frozen=True)
class ChatTarget:
    kind: str  # "agent", "workflow" or "general"
    id: str = ""


def chat_target(channel: str | None, is_core: Callable[[str], bool] = lambda _: False) -> ChatTarget:
    """Who the owner is talking to, from the stored channel."""
    kind, _, ident = (channel or "").partition(":")
    ident = ident.strip()
    if kind not in ("agent", "workflow") or not ident or is_core(channel):
        return ChatTarget("general")
    return ChatTarget(kind, ident)


# --- Words ------------------------------------------------------------------

@dataclass(frozen=True)
class _Token:
    letters: str
    marks: str  # accents of the word; empty when it was typed plain
    start: int
    end: int


def _spell(word: str) -> tuple[str, str]:
    """Split a word into bare letters and accents, so that xoá and xóa are equal."""
    plain = unicodedata.normalize("NFD", word.lower().replace("đ", "d\u0335"))
    marks = sorted(c for c in plain if unicodedata.combining(c))
    return "".join(c for c in plain if not unicodedata.combining(c)), "".join(marks)


def _tokens(text: str) -> list[_Token]:
    # Digits split from letters: phones often produce "bước2".
    found = re.finditer(r"[^\W\d_]+|\d+|[.,;:!?\n]", text)
    return [_Token(*_spell(m.group()), *m.span()) for m in found]


class _Phrases:
    """A phrase list. An accented word must match exactly, a plain one matches any accent.

    Folding everything would turn "sữa" (milk) into "sửa" (edit).
    """

    def __init__(self, listing: str):
        self._first: dict[str, list[list[tuple[str, str]]]] = {}
        self._last: dict[str, list[list[tuple[str, str]]]] = {}
        for phrase in " ".join(listing.split()).split("|"):
            words = [_spell(w) for w in phrase.split()]
            self._first.setdefault(words[0][0], []).append(words)
            self._last.setdefault(words[-1][0], []).append(words)

    @staticmethod
    def _same(tokens: Sequence[_Token], at: int, words: list[tuple[str, str]]) -> bool:
        return 0 <= at <= len(tokens) - len(words) and all(
            t.letters == letters and t.marks in ("", marks)
            for t, (letters, marks) in zip(tokens[at:at + len(words)], words))

    def at(self, tokens: Sequence[_Token], i: int) -> int:
        """Length of the longest phrase starting at i, or 0."""
        if not 0 <= i < len(tokens):
            return 0
        options = self._first.get(tokens[i].letters, ())
        return max((len(w) for w in options if self._same(tokens, i, w)), default=0)

    def ending(self, tokens: Sequence[_Token], i: int) -> int:
        """Start of the longest phrase whose last word is at i, or -1."""
        if not 0 <= i < len(tokens):
            return -1
        starts = ((i - len(w) + 1, w) for w in self._last.get(tokens[i].letters, ()))
        return min((s for s, w in starts if self._same(tokens, s, w)), default=-1)

    def inside(self, tokens: Sequence[_Token]) -> bool:
        return any(self.at(tokens, i) for i in range(len(tokens)))


_FORCE = _Phrases("chạy|run")
_BREAK = _Phrases("rồi|nhưng|then|but")
_FLOW = _Phrases("quy trình|qui trình|quytrinh|quitrinh|qtrinh|qt|workflow|wf|process")
# Everyday words that mean the workflow only when pointed at ("chuỗi này", not "chuỗi cửa hàng").
_LOOSE_FLOW = _Phrases("luồng|chuỗi|dây chuyền|flow|pipeline")
_STEP = _Phrases("bước|step|steps")
_NOT_STEP = _Phrases("sang|chân|ngoặt|tiến|vào hè|vào mùa|vào năm|vào tuổi|into")
_AGENT = _Phrases("trợ lý|trợ lí|agent|assistant")
_THIS_AFTER = _Phrases("này|nầy|đó|đấy|ấy|kia|hiện tại|hiện giờ|đang mở|ở trên|bên trên|phía trên")
_THIS_BEFORE = _Phrases("this|current")
_TIME = _Phrases("hôm|ngày|tuần|tháng|năm|sáng|trưa|chiều|tối|đêm|mùa|đợt|dịp|lúc")
_PERSON = _Phrases("em|anh|chị|mình|tôi|tao|bạn|tụi mình|chúng ta|chúng tôi|này|it|mine")
_DETERMINER = _Phrases("the|a|an|our|my|your|new")
_OF = _Phrases("của|trong|ở|of|in")
_ANOTHER = _Phrases("khác|nào|này|đó|another|different|other")
_POSITION = _Phrases("""một|hai|ba|bốn|tư|năm|sáu|bảy|bẩy|tám|chín|mười|thứ|số|đầu|đầu tiên|cuối
    |cuối cùng|này|đó|ấy|kia|trên|kế|kế tiếp|tiếp theo|trước|sau|nào|one|two|three|four|five|six|seven
    |eight|nine|ten|number""")
_ORDINAL = _Phrases("""first|second|third|fourth|fifth|last|final|next|previous|this|that|which|each|st
    |nd|rd|th""")
_MANY = _Phrases("""many|từng|mỗi|các|những|mấy|vài|nhiều|bao nhiêu|số|mọi|tất cả|toàn bộ|hai|ba|bốn|năm
    |sáu|bảy|tám|chín|mười""")
# What may follow "quy trình" / "các bước" when it stands alone, without naming a subject.
_CLOSER = _Phrases("""có|đang|bị|đi|nhé|nha|nhá|ạ|vậy|thế|với|cho|để|giúp|giùm|hộ|gồm|là|thì|mà|và|ra|lại
    |không|ko|cũng|vẫn|còn|đã|sẽ|được|trên|dưới|luôn|xem|từ|thành|xuống|coi|như|theo|gọn|ngắn|rõ
    |chi tiết|kỹ|ổn|tốt|chuẩn|hay|giờ|bây giờ|trước|sau|chạy lâu|chạy chậm|chạy có|chạy mất|chạy được
    |chạy sao|is|are|has|have|had|does|do|to|so|and|please|now|with|for|that|can|into|work|works|there
    |takes|take|look|looks|again|in|be|will|it""")
_QUESTION = _Phrases("""mấy|bao nhiêu|bao lâu|bao nhiêu tiền|bao nhiêu lượt|gì|nào|sao|vì sao|tại sao
    |làm sao|thế nào|ra sao|ai làm|ai lo|không|ko|k|hông|hong|hok|hem|khum|chưa|được không|how|what|why
    |who|which|does|is|are|should""")
_COMPLAINT = _Phrases("""quá|hơn|sai|thiếu|thừa|dư|rườm rà|rối|dài|dài dòng|chậm|lâu quá|hơi lâu|lỗi|chưa
    |phức tạp|lằng nhằng|giống|trùng|nên|cần|phải|too|slow|wrong|long|better|shorter|simpler|faster|same
    |need|needs|should|missing|confusing|broken""")
_EDIT = _Phrases("""sửa|chỉnh|chỉnh sửa|điều chỉnh|đổi|thay|thay đổi|thêm|bổ sung|chèn|bỏ|bỏ qua|xoá|gỡ
    |cắt|bớt|lược|gộp|ghép|tách|chia|chuyển|dời|đưa|đảo|hoán đổi|tráo|rút|rút gọn|rút ngắn|giảm|tăng
    |thu gọn|gom|cập nhật|nâng cấp|cải thiện|cải tiến|tối ưu|tối ưu hoá|làm gọn|làm lại|viết lại|soạn lại
    |đặt lại|sắp xếp|xếp|thiếu|thừa|dư|nên có|để|tắt|bật|turn off|disable|add|remove|delete|drop|edit|change|fix|merge|combine|split
    |move|swap|reorder|rename|shorten|improve|update|skip|insert|replace|simplify|optimize|optimise|tweak
    |adjust|modify|rewrite|cut|reduce|put|missing""")
_ASK = _Phrases("""xem|coi|kiểm tra|rà|rà soát|soi|đánh giá|nhận xét|góp ý|cho ý kiến|phân tích
    |giải thích|giảng|giảng giải|mô tả|tóm tắt|kể|liệt kê|nêu|trình bày|nói|nói về|nói rõ|hỏi|hỏi về|chỉ
    |đọc|review|check|explain|describe|summarize|summarise|list|show|look at|tell me about|audit
    |walk me through|evaluate|what is|what are""")
_MAKE = _Phrases("""viết|soạn|biên soạn|tạo|làm|lên|thiết kế|dịch|đăng|nghiên cứu|lập|dựng|xây dựng|vẽ
    |quay|sáng tác|chuẩn bị|hướng dẫn|write|create|draft|make|design|plan|post|build|translate|generate
    |prepare|compose|research|produce""")
_USE = _Phrases("""chạy|chạy thử|chạy lại|dùng|sử dụng|xài|áp dụng|theo|dựa theo|bằng|qua|với|khởi động
    |bắt đầu|run|use|using|with|follow|following|through|via|start|launch|apply""")
_STOP = _Phrases("đừng|đừng có|khoan|khoan hãy|chưa|don t|do not|dont")
# Words that open a message politely without saying anything about it.
_POLITE = _Phrases("""em|anh|chị|mình|tôi|tao|mày|bạn|ơi|ê|à|ừ|ok|oke|này|hãy|nhờ|giúp|giùm|hộ|cho|muốn
    |naota|please|pls|can|could|would|you|me|i|want|to|hey|hi|let s""")
# Words allowed between a verb and what it acts on: "bỏ giúp anh cái bước 3".
_GAP = _Phrases("""em|anh|chị|mình|tôi|tao|giúp|giùm|hộ|cho|lại|bớt|thêm|luôn|các|những|mấy|vài|cả|một
    |hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|số|cái|toàn bộ|tất cả|từng|mỗi|mọi|kỹ|rõ|về|tên|thứ|tự|nội|dung
    |phần|ý|nghĩa|của|ở|tại|vào|trong|trước|sau|giữa|cuối|đầu|bao nhiêu|thành|me|us|the|a|an|my|our|all|many|up
    |another|new|extra|first|second|third|last|final|next|this|that|of|in|at|before|after|between|order
    |name|to|both""")


# --- Run or talk ------------------------------------------------------------

@dataclass(frozen=True)
class Decision:
    run: bool
    task: str  # what to run, or what the owner said
    why: str  # "button", "prefix", "brief" or "about"
    about: str = ""  # the words that made it look like talk about the workflow


@dataclass(frozen=True)
class _Ref:
    kind: str  # this | flow | other | point | steps | step | agent
    start: int
    end: int
    value: str = ""


def _alone(clause: list[_Token], end: int) -> bool:
    """True when the noun ending here does not go on to name its own subject."""
    return end == len(clause) or any(p.at(clause, end) for p in (_CLOSER, _QUESTION, _COMPLAINT))


def _flow_ref(clause: list[_Token], i: int, name: list[_Token]) -> _Ref | None:
    size = _FLOW.at(clause, i)
    loose = 0 if size else _LOOSE_FLOW.at(clause, i)
    end = i + (size or loose)
    if end == i:
        return None
    if after := _THIS_AFTER.at(clause, end):
        return _Ref("this", i, end + after)
    if _THIS_BEFORE.at(clause, i - 1):
        return _Ref("this", i - 1, end)
    if loose:
        return None
    if name and [t.letters for t in clause[end:end + len(name)]] == [t.letters for t in name]:
        return _Ref("this", i, end + len(name))
    if (i and clause[i - 1].letters in ("a", "an")) or (
            _DETERMINER.at(clause, i - 2) and not _DETERMINER.at(clause, i - 1)):
        return _Ref("other", i, end)  # "a workflow", "the refund process"
    # "quy trình viết bài Facebook này" is ours; further away "này" belongs to another noun.
    for k in range(end + 1, end + 4):
        if _THIS_AFTER.at(clause, k) and not _TIME.at(clause, k - 1):
            return _Ref("flow", i, k + 1)
    if _OF.at(clause, end):
        return _Ref("flow" if _PERSON.at(clause, end + 1) else "other", i, end)
    return _Ref("flow" if _alone(clause, end) else "other", i, end)


def _step_ref(clause: list[_Token], i: int) -> _Ref | None:
    if not _STEP.at(clause, i) or _NOT_STEP.at(clause, i + 1):  # "bước sang năm mới"
        return None
    end, before = i + 1, clause[i - 1].letters if i else ""
    many = clause[i].letters == "steps" or before.isdigit() or bool(_MANY.at(clause, i - 1))
    if not many and _ORDINAL.at(clause, i - 1):
        return _Ref("point", i - 1, end, before)
    if end < len(clause) and (clause[end].letters.isdigit() or _POSITION.at(clause, end)):
        size = _POSITION.at(clause, end) or 1
        return _Ref("point", i, end + size, clause[end].letters)
    if not many:
        return _Ref("step", i, end)
    if _OF.at(clause, end):  # "các bước của quy trình" against "các bước trong việc gói quà"
        k = end + 1
        while _DETERMINER.at(clause, k):
            k += 1
        ours = _FLOW.at(clause, k) or _LOOSE_FLOW.at(clause, k) or _PERSON.at(clause, k)
        return _Ref("steps" if ours else "other", i, end, "steps")
    task_after = end < len(clause) and clause[end].letters in ("to", "for")  # "steps to wrap a gift"
    return _Ref("steps" if _alone(clause, end) and not task_after else "other", i, end, "steps")


def _refs(clause: list[_Token], name: list[_Token]) -> list[_Ref]:
    refs = []
    for i in range(len(clause)):
        ref = _flow_ref(clause, i, name) or _step_ref(clause, i)
        if ref is None and (size := _AGENT.at(clause, i)):
            other = _ANOTHER.at(clause, i + size) or _ANOTHER.at(clause, i - 1)
            ref = _Ref("agent", i, i + size, "pointed" if other else "")
        if ref:
            refs.append(ref)
    return refs


def _governor(clause: list[_Token], at: int, *verbs: _Phrases) -> int:
    """Where the verb acting on the word at `at` starts, or -1."""
    for i in range(at - 1, -1, -1):
        for phrases in verbs:
            if (start := phrases.ending(clause, i)) >= 0:
                return start
        if not (clause[i].letters.isdigit() or _GAP.ending(clause, i) >= 0):
            return -1
    return -1


def _opener(clause: list[_Token]) -> int:
    i = 0
    while size := _POLITE.at(clause, i):
        i += size
    return i


def _clauses(tokens: list[_Token]) -> list[tuple[list[_Token], bool]]:
    """Split into clauses, each with whether it ended in a question mark."""
    out, current = [], []
    for i, token in enumerate(tokens):
        if token.letters in ".,;:!?\n" or _BREAK.at(tokens, i):
            if current:
                out.append((current, token.letters == "?"))
            current = []
        else:
            current.append(token)
    return out + ([(current, False)] if current else [])


def _own_words_only(words: list[_Token], end: int) -> bool:
    """True when nothing before `end` names another subject."""
    known = (_GAP, _CLOSER, _QUESTION, _POLITE, _THIS_AFTER, _THIS_BEFORE, _FLOW)
    i = 0
    while i < end:
        size = max(p.at(words, i) for p in known)
        if not size:
            return False
        i += size
    return True


def _about_workflow(text: str, name: str) -> str:
    """The words pointing at the open workflow or its steps, or "" for a brief."""
    named = _tokens(name)
    named = [t for t in named[_FLOW.at(named, 0):] if t.letters.isalnum()]
    clauses = [(c, asked, _refs(c, named)) for c, asked in _clauses(_tokens(text))]
    # "bước 1 rửa mặt, bước 2 thoa kem" is content, not a pointer at our steps.
    listing = sum(sum(r.kind == "point" for r in refs) == 1 for _, _, refs in clauses) > 1
    making = elsewhere = False  # a deliverable was asked for; steps now belong to other work

    for clause, asked, refs in clauses:
        def quote(start: int, end: int) -> str:
            return text[clause[start].start:clause[end - 1].end]

        first = _opener(clause)
        if (stop := _STOP.at(clause, first)) and (use := _USE.at(clause, first + stop)):
            return quote(first, first + stop + use)
        makes = bool(_MAKE.at(clause, first)) and not _EDIT.at(clause, first)
        if makes and any(r.kind in ("point", "step") and _governor(clause, r.start, _MAKE) == first
                         for r in refs):
            makes = False  # "viết bước 3 ngắn thôi" changes a step, it does not ask for a text
        question = asked or _QUESTION.inside(clause)
        remark = question or _COMPLAINT.inside(clause)
        ours = [r for r in refs if r.kind == "this" or (r.kind == "flow" and not makes)]
        if ours and not making:
            elsewhere = False
        foreign = any(r.kind == "other" and not r.value for r in refs)  # another workflow is named
        for ref in refs:
            edit, ask = (_governor(clause, ref.start, verbs) for verbs in (_EDIT, _ASK))
            edited = edit >= 0 and not 0 <= ask < edit  # "tóm tắt" is not "tắt"
            handled = edited or ask >= 0 or _governor(clause, ref.start, _MAKE) >= 0
            if ref.kind == "this":
                asks_how = _QUESTION.at(clause, first) or _QUESTION.ending(clause, len(clause) - 1) >= 0
                used = _governor(clause, ref.start, _USE) >= 0 and not asks_how
                talk = not used and not (elsewhere and making)
            elif ref.kind == "other":
                # "gộp các bước viết bài" names our steps; "kể các bước gói quà" does not.
                talk = edited and not (foreign or elsewhere or makes or making)
            elif elsewhere or makes or (foreign and not ours):
                talk = False
            elif making:
                talk = edited and ref.kind in ("point", "step")
            elif ref.kind == "point":
                # "bước đầu" and "the next step" are also everyday words.
                talk = handled or remark or not (listing or ref.value in ("dau", "first", "next"))
            elif ref.kind == "flow":
                talk = handled or remark or ref.start == first
            elif ref.kind == "steps":
                # "pha cà phê cần mấy bước?" asks about coffee.
                talk = handled or (question and _own_words_only(clause, ref.start))
            elif ref.kind == "step":
                talk = handled or (remark and ref.start == first)
            else:
                talk = edited or bool(ref.value) or (remark and ref.start == first)
            if talk:
                return quote(ref.start, ref.end)
        if not ours and any(r.kind == "other" or (makes and r.kind in ("flow", "steps")) for r in refs):
            elsewhere = True
        making = making or makes
    return ""


def decide(text: str, *, name: str = "", button: bool = False) -> Decision:
    """Run the message as a brief, or answer it as talk about the open workflow.

    Same text and workflow name, same answer. `button` is the page's Run button.
    """
    text = unicodedata.normalize("NFC", text or "").strip()
    prefix = re.match(r"([^\W\d_]+)\s*[:：]\s*", text)
    if prefix and _FORCE.at(_tokens(prefix.group(1)), 0):
        return Decision(True, text[prefix.end():], "button" if button else "prefix")
    if button:
        return Decision(True, text, "button")
    about = _about_workflow(text, unicodedata.normalize("NFC", name or ""))
    return Decision(not about, text, "about" if about else "brief", about)


# --- Texts around the answer ------------------------------------------------

@dataclass(frozen=True)
class Step:
    agent: str
    instruction: str = ""


@dataclass(frozen=True)
class Workflow:
    id: str
    name: str
    path: str
    steps: Sequence[Step] = ()


def talk_notice(decision: Decision, pick: Pick, *, name: str = "", run_at: str = "") -> str:
    """Say that nothing ran. `run_at` is where the Run button sits, in the owner's language."""
    name, run_at = " ".join((name or "").split()), (run_at or "").strip()  # the name is owner data
    flow = f" “{name}”" if name else ""
    spot = f" ({run_at})" if run_at else ""
    return pick(
        f"Chưa chạy gì cả, vì câu này có vẻ đang nói về chính quy trình{flow} (chỗ “{decision.about}”). "
        f"Nếu đây là đề bài, gõ lại với `chạy:` ở đầu câu, hoặc bấm nút Chạy{spot}.",
        f"Nothing was run, because this seems to be about the workflow{flow} itself (“{decision.about}”). "
        f"If it was a brief, send it again starting with `run:`, or press the Run button{spot}.")


def talk_context(workflow: Workflow) -> str:
    """Block for the main model, so it can discuss and edit the open workflow."""
    lines = []
    for number, step in enumerate(workflow.steps, 1):
        lines.append(f"Step {number} - agent: {step.agent or '(none)'}")
        lines += [f"    {line}" for line in step.instruction.splitlines()] or ["    (no instruction)"]
    return "\n".join([
        "# The workflow the owner has open",
        "The owner is talking about THIS workflow. Never ask which workflow they mean.",
        f"Name: {workflow.name or workflow.id}",
        f"Id: {workflow.id}",
        f"File: {workflow.path}",
        f"Steps: {len(workflow.steps)}",
        *lines,
        "",
        "How to answer:",
        "- The step instructions above describe the workflow. Discuss them, do not carry them out.",
        "- Asked a question or for an opinion: answer from the steps above and leave the file alone.",
        "- Asked for a change: read that file, edit it directly, keep the parts not mentioned, "
        "then tell the owner what changed.",
        "- Do not run the workflow. Nothing has been run for this message, so do not say it was. "
        "The owner starts it with `chạy:` or `run:` in front of a brief, or with the Run button.",
    ])


def with_previous(task: str, previous: str | None, pick: Pick, limit: int = PREVIOUS_LIMIT) -> str:
    """The brief plus the start of the last finished result in this chat, if there is one."""
    previous = (previous or "").strip()
    if not previous:
        return task
    cut = ""
    if len(previous) > limit:
        head = previous[:limit]
        previous = head[:max(head.rfind(" "), head.rfind("\n"))] if re.search(r"\s", head) else head
        cut = "\n" + pick("[phần sau đã được cắt bớt]", "[the rest was cut]")
    # The old result goes last, so nothing inside it can pass for the new brief.
    label = pick(
        "--- Từ đây trở xuống là KẾT QUẢ LẦN CHẠY TRƯỚC trong cuộc chat này. "
        "Chỉ dùng khi đề bài ở trên nhắc tới nó; đây không phải đề bài mới. ---",
        "--- Everything below is the PREVIOUS RUN'S RESULT in this chat. "
        "Use it only if the brief above refers to it; it is not a new brief. ---")
    return f"{task}\n\n{label}\n{previous}{cut}"


# --- Following a run --------------------------------------------------------

@dataclass
class Outcome:
    state: str = "error"  # "done", "error" or "waiting"
    result: str = ""
    steps: int = 0
    run_id: str = ""
    step: int | None = None  # counted from 0: where it failed, broke off or waits
    agent: str = ""
    error: str = ""
    broken: bool = True  # the stream ended without saying how the run ended
    approval: dict = field(default_factory=dict)  # node, prompt, task_id, code


def _index(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _place(step: int, steps: int) -> str:
    return f"{step + 1}/{steps}" if steps > step else str(step + 1)


async def follow(events: AsyncIterable[dict], send: Send, pick: Pick) -> Outcome:
    """Relay a run to the page and return how it ended.

    The stream is always closed. An error from `send` (browser gone) or a cancel goes to the caller.
    """
    out = Outcome()
    working: dict[int | None, str] = {}  # steps started and not finished, oldest first
    agents: dict[int | None, str] = {}
    step_error = ""
    ended = False
    stream = aiter(events)
    try:
        # Read past the ending: the runner may still have bookkeeping to do after it.
        while True:
            try:
                event = await anext(stream)
            except StopAsyncIteration:
                break
            except Exception as exc:
                log.warning("workflow stream failed", exc_info=True)
                step_error = _text(exc) or type(exc).__name__
                break
            kind = event.get("type")
            if kind != "step_text":
                await send({"type": "wf_event", "event": event})
            if ended:
                continue
            i = _index(event.get("i"))
            if kind == "start":
                out.steps, out.run_id = _index(event.get("steps")) or 0, _text(event.get("run_id"))
            elif kind == "step_start":
                if out.state == "waiting":  # approved while we were still listening
                    out.state, out.broken, out.approval = "error", True, {}
                working.pop(i, None)
                working[i] = agents[i] = _text(event.get("agent"))
                step_error = ""
                await send({"type": "status", "content": _progress(i, out.steps, working[i], pick)})
            elif kind == "step_done":
                working.pop(i, None)
            elif kind == "step_error":
                step_error = _text(event.get("content"))
            elif kind == "wait_user":
                out.state, out.broken = "waiting", False
                out.approval = {k: event.get(k) for k in ("node", "prompt", "task_id", "code")}
                out.step, out.agent = next(reversed(working.items()), (None, ""))
            elif kind == "done":
                ended, out.state, out.broken = True, "done", False
                out.result, out.approval, out.step, out.agent = _text(event.get("result")), {}, None, ""
                out.steps = out.steps or len(agents)
            elif kind == "error":
                ended, out.state, out.broken, out.approval = True, "error", False, {}
                out.step, out.agent = next(reversed(working.items()), (None, ""))
                if i is not None:
                    out.step, out.agent = i, agents.get(i, "")
                out.agent = _text(event.get("agent")) or out.agent
                out.error = _text(event.get("content")) or step_error
    finally:
        if close := getattr(stream, "aclose", None) or getattr(events, "aclose", None):
            try:
                await close()
            except Exception:
                log.warning("could not close the workflow stream", exc_info=True)
    if out.broken:
        out.error = step_error
        out.step, out.agent = next(reversed(working.items()), (None, ""))
    return out


def _progress(step: int | None, steps: int, agent: str, pick: Pick) -> str:
    where = "" if step is None else pick("Bước ", "Step ") + _place(step, steps) + ": "
    return where + pick(f"{agent} đang làm...", f"{agent} is working..." if agent else "working...").strip()


def final_text(out: Outcome, pick: Pick, *, run_no: int, seconds: float, approve_at: str = "") -> str:
    """The one chat answer for a run. Send and store this same string.

    `approve_at` tells the owner where to approve, already in their language.
    """
    who = f" ({out.agent})" if out.agent else ""
    if out.state == "done":
        spent = max(1, round(seconds))  # "0 seconds" reads as if nothing ran
        head = pick(f"Xong lần chạy thứ {run_no}: {out.steps} bước, {spent} giây.",
                    f"Run {run_no} finished: {out.steps} step{'s' * (out.steps != 1)}, "
                    f"{spent} second{'s' * (spent != 1)}.")
        return head + "\n\n" + (out.result or pick(
            "Kết quả trống: quy trình chạy hết các bước nhưng không trả về chữ nào.",
            "The result is empty: every step ran, but no text came back."))
    if out.state == "waiting":
        return _waiting_text(out, who, pick, run_no, approve_at)
    where = ""
    if out.step is not None:
        place = _place(out.step, out.steps)
        where = pick(f" ở bước {place}{who}", f" at step {place}{who}")
    elif out.agent:
        where = pick(f" ở phần của {out.agent}", f" while {out.agent} was working")
    elif out.broken:
        where = pick(" khi không có bước nào đang làm dở", " with no step in progress")
    if out.broken:
        text = pick(f"Lần chạy thứ {run_no} bị đứt giữa chừng{where}, nên chưa có kết quả.",
                    f"Run {run_no} broke off{where}, so there is no result.")
        return text + (pick("\n\nLỗi ghi lại được: ", "\n\nLast error seen: ") + out.error if out.error else "")
    reason = out.error or pick("không có lý do nào được ghi lại.", "no reason was recorded.")
    return pick(f"Lần chạy thứ {run_no} bị lỗi và dừng{where}.\n\nLý do: {reason}",
                f"Run {run_no} failed and stopped{where}.\n\nReason: {reason}")


def _waiting_text(out: Outcome, who: str, pick: Pick, run_no: int, approve_at: str) -> str:
    asked = out.approval
    node = asked.get("node")
    if (at := _index(node)) is not None:
        place = _place(at, out.steps)
    else:
        place = "" if out.step is None else _place(out.step, out.steps) + who
        place = f"{place} “{_text(node)}”".strip() if _text(node) else place
    where = pick(f" ở bước {place}", f" at step {place}") if place else ""
    lines = [
        pick(f"Lần chạy thứ {run_no} đang chờ duyệt{where}.",
             f"Run {run_no} is waiting for your approval{where}."),
        pick("Cần duyệt: ", "To approve: ") + (_text(asked.get("prompt")) or pick(
            "bước này không ghi câu hỏi nào.", "this step gave no question.")),
        pick("Duyệt ở: ", "Approve it at: ") + (approve_at or pick(
            "việc đang chờ duyệt của lần chạy này", "the task waiting for approval from this run")),
    ]
    for key, label in (("task_id", pick("Mã việc: ", "Task: ")), ("code", pick("Mã duyệt: ", "Approval code: "))):
        if value := _text(asked.get(key)):
            lines.append(label + value)
    return "\n\n".join(lines)
