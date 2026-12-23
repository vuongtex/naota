"""The sentences owners already know, for the goal units.

The units write their own words; `say` puts the sentence the app has always shown in its place, so a
card, an answer or a notice reads the same after an update. A sentence not listed here is shown as
the unit wrote it. Percent marks fill in the same order as in the unit's own sentence."""
import localefmt
from goal_notices import BLOCKED, BRIEF, CONFLICT, LOST, GoalNotices, one_line, yes

KNOWN = {
    # why a criterion stands where it does
    "nội dung đang trống": ("sản phẩm rỗng", "the output is empty"),
    "mới có %d trên %d ký tự": ("mới %d ký tự, cần ít nhất %d", "%d characters so far, at least %d needed"),
    "bạn nói chưa được": ("người dùng nói cần chỉnh", "you asked for changes"),
    "lần xác nhận trước là cho bản cũ": (
        "xác nhận trước đó là cho bản sản phẩm cũ; chờ xác nhận bản mới",
        "the earlier confirmation was for an older version; waiting for you to confirm the new one"),
    "chờ bạn xem": ("chờ người dùng xác nhận", "waiting for your confirmation"),
    "chưa có sản phẩm để xem": ("chờ người dùng xác nhận", "waiting for your confirmation"),
    "chưa làm ra bản nào": ("chưa có bằng chứng", "no evidence yet"),
    "chưa lưu được bằng chứng": ("không lưu được bằng chứng", "the evidence could not be kept"),
    "bản mới làm hỏng điều này nên chưa được dùng": (
        "bản mới làm điều kiện bảo vệ này không còn đúng; bản đang hợp lệ được giữ, bản mới ở vùng làm việc",
        "the new version breaks this protective condition; the valid version was kept and the new one "
        "stays in the work area"),
    "Đang bắt đầu bằng một bước nhỏ, sửa được, vì chủ còn phân vân.": (
        "Người dùng chưa rõ mong muốn; bắt đầu bằng một bước khám phá nhỏ, sửa được",
        "What the owner wants is not clear yet; starting with one small step that can be changed"),
    # answers of the goal addresses
    "Không tìm thấy bộ não này.": ("Không tìm thấy brain", "Brain not found"),
    "Không tìm thấy mục tiêu này.": ("Không có mục tiêu này trong brain", "No such goal in this brain"),
    "Không tìm thấy cuộc chat này.": ("Không có phiên này trong brain", "No such session in this brain"),
    "Mã tin nhắn không đúng.": ("message_ref phải có dạng msg:<phiên>:<id>",
                                "message_ref must be msg:<session>:<id>"),
    "Chỉ theo đuổi được tin do chính bạn gửi.": ("Chỉ lập mục tiêu từ tin của người dùng",
                                                 "A goal can only come from a user message"),
    "Trợ lý của cuộc chat này chưa bật Auto, hoặc cần mở cuộc chat mới.": (
        "Trợ lý chưa bật Auto, hoặc cần mở phiên chat mới",
        "The assistant has Auto turned off, or this needs a new chat"),
    "Trợ lý này đang tắt Auto nên chưa nhận góp ý. Bạn bật Auto rồi gửi lại nhé.": (
        "Trợ lý chưa bật Auto", "The assistant has Auto turned off"),
    "Tin này đã thuộc một mục tiêu khác.": ("Tin này đã gắn với mục tiêu của trợ lý khác",
                                            "This message already belongs to another goal"),
    "Mục tiêu đã đổi, bạn xem lại thẻ mới nhé.": ("Mục tiêu đã đổi, xem lại thẻ",
                                                 "The goal changed, please review the card"),
    # commands of the card
    "AI đang chọn cho việc nền chưa chạy được. Bạn vào trang Models chọn AI khác rồi bấm lại.": (
        "Bộ não việc nền vẫn chưa chạy được việc Auto. Ở trang Mô hình, đổi bộ não việc nền sang "
        "Claude Code, ChatGPT (Codex) hoặc một bộ não API rồi thử lại.",
        "The background engine still cannot run Auto work. On the Models page, switch the background "
        "engine to Claude Code, ChatGPT (Codex) or an API engine, then retry."),
    "Chưa làm tiếp được vì điều cần giữ chưa ổn: ": ("điều kiện bảo vệ vẫn chưa đúng: ",
                                                    "a protective condition still does not hold: "),
    "Bạn đã nói Naota hiểu chưa đúng. Bạn nhắn thêm trong chat để Naota hiểu lại nhé.": (
        "cách hiểu đang bị đánh dấu chưa đúng; nói rõ hơn trong khung chat để Naota sửa cách hiểu",
        "the understanding is marked as wrong; say more in the chat so Naota can correct it"),
    "Mục tiêu này đã dùng hết số lượt AI được phép.": (
        "đã hết hạn mức lượt gọi của mục tiêu", "this goal has used all of its model calls"),
    # after a chat turn
    "Naota đã nhận mục tiêu này và sẽ làm tiếp ở nền.": (
        "Naota đã lập mục tiêu từ việc này.", "Naota set a goal from this request."),
    "Naota đã cập nhật mục tiêu theo lời bạn.": (
        "Naota đã cập nhật cách hiểu mục tiêu.", "Naota updated its understanding of the goal."),
    # the Auto page
    "Không tìm thấy bộ não.": ("Không tìm thấy brain", "Brain not found"),
    "Thiếu tên trợ lý.": ("Thiếu trợ lý", "Missing assistant"),
    "Không tìm thấy file của trợ lý.": ("Không có file trợ lý này trong brain",
                                       "No such assistant file in this brain"),
    "Auto của Naota Core luôn chạy.": ("Naota Core luôn bật Auto, không tắt được",
                                      "Auto is always on for Naota Core and cannot be switched off"),
    "Trợ lý này đang chờ bạn xác nhận.": ("Trợ lý cần chủ dự án xác nhận trước",
                                         "The assistant needs confirmation first"),
    "Không tìm thấy trợ lý.": ("Không có trợ lý này trong brain", "No such assistant in this brain"),
    "Trợ lý này không chờ xác nhận.": ("Trợ lý này không cần xác nhận",
                                      "This assistant does not need confirmation"),
    "Thiếu số bản của mục tiêu.": ("Cần expected_revision", "expected_revision is required"),
    "Không tìm thấy mục tiêu.": ("Không có mục tiêu này trong brain", "No such goal in this brain"),
    "Mục tiêu đã đổi, hãy xem lại.": ("Mục tiêu đã đổi", "The goal changed"),
    "Đã bỏ người soát. Hãy giao một việc kiểm cho trợ lý.": (
        "Naota đã bỏ người review cố định. Cần kiểm chứng thì giao một việc riêng cho trợ lý phù hợp ở tab "
        "Công việc.",
        "Fixed reviewers were removed. To get a check, assign a separate job to a suitable assistant on the "
        "Jobs tab."),
}


def say(vi, en):
    return localefmt.chu(*KNOWN.get(vi, (vi, en)))


# ---------------------------------------------------------------- notices

_ENGINE = (
    "bộ não chạy việc nền đang chọn chưa làm được việc Auto. Vào trang Mô hình, đổi bộ não việc nền sang "
    "Claude Code, ChatGPT (Codex) hoặc một bộ não API, rồi bấm Thử lại trên thẻ việc. "
    "Chưa gỡ thì Naota tự đóng việc này sau 3 ngày",
    "the selected background engine cannot run Auto work. On the Models page, switch the background engine to "
    "Claude Code, ChatGPT (Codex) or an API engine, then press Retry on the job card. "
    "If nothing changes, Naota closes this job by itself after 3 days")
_PAUSED = ("Mục tiêu tạm dừng: {name}. Lý do: ", "Goal paused: {name}. Reason: ")
_KEPT = ("Bản Naota vừa làm chưa được đăng, vẫn nằm trong vùng làm việc của mục tiêu.",
         "The version Naota just made was not published; it stays in the goal's work area.")


def _reason(vi, en):
    return _PAUSED[0] + vi + ".", _PAUSED[1] + en + "."


PHRASES = {
    "product": ("Sản phẩm: {link}.", "Output: {link}."),
    "succeeded": ("Mục tiêu đã đạt: {name}.", "Goal achieved: {name}."),
    "succeeded_proof": ("Naota đã kiểm bằng chứng theo {count} tiêu chí.",
                        "Naota checked the evidence against {count} criteria."),
    "succeeded_brief": ("Đã đạt: {name}.", "Done: {name}."),
    "maintained": (
        "Đã cập nhật theo mục tiêu duy trì: {name}. Naota đã kiểm bằng chứng theo tiêu chí.",
        "Updated for the ongoing goal: {name}. Naota checked the evidence against its criteria."),
    "maintained_next": (
        "Naota sẽ xem lại định kỳ có giới hạn, chỉ báo khi có thay đổi đáng kể.",
        "Naota will review it on a bounded schedule and only report meaningful changes."),
    "maintained_brief": ("Đã cập nhật: {name}.", "Updated: {name}."),
    "product_brief": ("Sản phẩm: {link}.", "Output: {link}."),
    "discovery_done": ("Bước khám phá đã xong: {name}.", "The exploration step is done: {name}."),
    "discovery_next": (
        "Đây mới là bước tìm hiểu, nhu cầu gốc CHƯA đóng; Naota chờ người dùng xem và nói hướng tiếp theo.",
        "This was only the discovery step; the original need is NOT closed yet. Naota is waiting for your "
        "direction."),
    "waiting_human": ("Đã xong phần kiểm được của mục tiêu: {name}.",
                      "The checkable part of this goal is done: {name}."),
    "waiting_criteria": ("Còn chờ người dùng xác nhận: {criteria}.",
                         "Still waiting for your confirmation: {criteria}."),
    "guard": ("Đã dừng mục tiêu {name} vì điều kiện bảo vệ không còn đúng: {guards}. Naota không tự chạy lại.",
              "Stopped the goal {name} because a protective condition no longer holds: {guards}. "
              "Naota will not restart it by itself."),
    "stalled": (
        "Naota tạm ngừng tự làm lại mục tiêu: {name}. Hai lượt gần nhất không tiến thêm theo tiêu chí, "
        "nên Naota chờ góp ý thay vì tiêu thêm lượt.",
        "Naota paused automatic retries for: {name}. The last two attempts made no progress against the "
        "criteria, so Naota is waiting for your feedback instead of spending more calls."),
    "stalled_next": ("Mục tiêu vẫn mở; góp ý hay nói rõ hơn là Naota làm tiếp.",
                     "The goal stays open; give feedback or clarify and Naota continues."),
    "deadline_passed": ("Đã qua hạn chót của mục tiêu mà chưa đạt: {name}.",
                        "The deadline for this goal passed before it was met: {name}."),
    "deadline_next": (
        "Naota không tự gia hạn và không tự kết luận; người dùng quyết định giữ, đổi hạn hay huỷ.",
        "Naota does not extend it or decide the outcome by itself; you choose to keep it, change the deadline "
        "or cancel."),
    "monitoring_lost": (
        "Naota đã ngừng theo dõi điều kiện bảo vệ của mục tiêu {name} vì trợ lý không còn được phép chạy "
        "({reason}). Không còn theo dõi: {guards}. Bật lại trợ lý thì Naota kiểm lại ngay trước mọi tác động.",
        "Naota stopped watching the protective conditions of {name} because the assistant is no longer allowed "
        "to run ({reason}). No longer watched: {guards}. Turn the assistant back on and Naota checks them again "
        "before any action."),
    "publish_drift": (
        "File {path} đã được sửa ngoài Naota sau lần Naota ghi, nên Naota không ghi đè và không làm lại. "
        "Naota tự kiểm lại file định kỳ; có góp ý thì Naota kiểm ngay.",
        "{path} was edited outside Naota after Naota last wrote it, so Naota will not overwrite it or redo the "
        "work. Naota re-checks the file periodically; give feedback and it checks right away."),
    "publish_existing": (
        "File {path} đã có sẵn và chưa được mục tiêu này tiếp nhận, nên Naota giữ nguyên file đó. " + _KEPT[0],
        "{path} already existed and this goal has not taken it over, so Naota left it as is. " + _KEPT[1]),
    "publish_changed": (
        "Naota không ghi đè {path} vì file đã được sửa sau lần Naota ghi trước, nên giữ nguyên file đó. "
        + _KEPT[0],
        "Naota did not overwrite {path} because the file changed after Naota last wrote it, so it was left as "
        "is. " + _KEPT[1]),
    "expired": (
        "Naota đã tự đóng việc: {name}. Việc kẹt {days} ngày ở chỗ Naota không tự gỡ được. "
        "Muốn làm lại thì nhắn lại yêu cầu trong chat.",
        "Naota closed this job by itself: {name}. It was stuck for {days} days on something Naota cannot clear "
        "on its own. To try again, send the request in chat again."),
    "failed": ("Cập nhật mục tiêu: {name}.", "Goal update: {name}."),
    "blocked_budget": _reason("đã dùng hết {budget} lượt gọi model dành cho mục tiêu này",
                              "it used all {budget} model calls set aside for it"),
    "blocked_guard": _reason(
        "có điều kiện bảo vệ chưa kiểm được ({guards}); Naota không đăng sản phẩm hay báo xong khi chưa biết "
        "điều kiện đó còn đúng",
        "a protective condition cannot be checked yet ({guards}); Naota will not publish or report done while "
        "it is unknown"),
    "blocked_engine": _reason(*_ENGINE),
    "blocked_final": _reason(
        "engine báo lỗi {code}: {error}. Naota ngừng tự thử lại; góp ý hay sửa cách hiểu thì Naota thử lại",
        "the engine reported {code}: {error}. Naota stopped retrying by itself; give feedback or clarify and it "
        "tries again"),
    "blocked_later": _reason(
        "engine báo lỗi {code}: {error}. Naota sẽ thử lại sau, không lặp liên tục",
        "the engine reported {code}: {error}. Naota will retry later, not in a loop"),
}
# The parts of each notice, joined into one paragraph; a part with nothing to fill in is left out.
PARTS = {
    "goal.succeeded": ("succeeded", "succeeded_proof", "product"),
    "goal.maintained": ("maintained", "product", "maintained_next"),
    "goal.discovery_done": ("discovery_done", "product", "discovery_next"),
    "goal.waiting_human": ("waiting_human", "product", "waiting_criteria"),
    "goal.guard": ("guard",),
    "goal.stalled": ("stalled", "product", "stalled_next"),
    "goal.deadline_passed": ("deadline_passed", "product", "deadline_next"),
    LOST: ("monitoring_lost",),
    "goal.expired": ("expired",),
    "goal.failed": ("failed",),
}


class Notices(GoalNotices):
    """The notices in the wording and layout owners already read."""

    def __init__(self, *parts):
        super().__init__(*parts, phrases=PHRASES)

    def compose(self, goal_id, kind, payload, detail="full"):
        return " ".join(super().compose(goal_id, kind, payload, detail).split("\n"))

    def _keys(self, kind, payload):
        if kind == CONFLICT:
            if yes(payload.get("drift")):
                return ("publish_drift",)
            return ("publish_changed" if yes(payload.get("had_baseline")) else "publish_existing",)
        if kind == BLOCKED:
            return super()._keys(kind, payload)[:1]
        return PARTS.get(kind, ("failed",))

    def _blanks(self, goal_id, payload):
        blanks = super()._blanks(goal_id, payload)
        goal = self.describe(goal_id) or {}
        code = self._code(payload)
        blanks.update(
            name=one_line(goal.get("understanding"), 500) or one_line(goal.get("quote"), 500) or str(goal_id),
            path=one_line(payload.get("path"), 1000) or blanks["link"][1:].split("](")[0],
            reason=code or "-", code=code or "-", error=one_line(payload.get("detail"), 300) or "-")
        blanks["guards"] = blanks["guards"] or "-"
        return blanks


assert set(BRIEF) <= set(PARTS)
