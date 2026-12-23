"""Stand-in sentences for goal notices, as (Vietnamese, English). The app hands in
its own set under the same keys. A line whose blanks cannot be filled is left out."""

PHRASES = {
    "succeeded": ("Đã đạt mục tiêu “{name}”.", "Goal reached: “{name}”."),
    "succeeded_proof": ("Căn cứ: bằng chứng của {count} tiêu chí.",
                        "Based on evidence for {count} criteria."),
    "product": ("Sản phẩm: {link}", "Result: {link}"),
    "maintained": ("Mục tiêu duy trì “{name}” đã đạt. Naota sẽ xem lại định kỳ.",
                   "The ongoing goal “{name}” is met. Naota will check on it regularly."),
    "succeeded_brief": ("Đã đạt: “{name}”.", "Done: “{name}”."),
    "maintained_brief": ("Đang giữ tốt: “{name}”.", "On track: “{name}”."),
    "product_brief": ("{link}", "{link}"),
    "discovery_done": ("Đã tìm hiểu xong cho “{name}”. Nhu cầu gốc chưa xong, bạn hãy chỉ "
                       "hướng đi tiếp.",
                       "Research for “{name}” is done. The need itself is not met yet: tell "
                       "Naota which way to go."),
    "waiting_human": ("Phần máy kiểm được của “{name}” đã đạt, còn chờ bạn xác nhận.",
                      "What Naota can check for “{name}” is met. It now waits for you."),
    "waiting_criteria": ("Cần bạn xác nhận: {criteria}", "Please confirm: {criteria}"),
    "guard": ("Đã dừng “{name}” vì một điều kiện bảo vệ không còn đúng. Naota không tự chạy "
              "lại, chỉ bạn mở lại được.",
              "“{name}” was stopped because a safeguard no longer holds. Naota will not restart "
              "it, only you can."),
    "guard_list": ("Điều kiện: {guards}", "Safeguard: {guards}"),
    "stalled": ("“{name}” chưa khá hơn sau các lượt gần nhất nên Naota thôi tự làm. Mục tiêu vẫn "
                "mở, bạn góp ý thì làm tiếp.",
                "“{name}” stopped improving, so Naota no longer retries by itself. The goal stays "
                "open: give feedback to continue."),
    "stalled_rounds": ("Đã làm {used} lượt, hai lượt gần nhất không khá hơn.",
                       "{used} rounds done, the last two brought no improvement."),
    "deadline_passed": ("“{name}” đã quá hạn mà chưa đạt. Naota không tự gia hạn, bạn quyết làm "
                        "tiếp hay thôi.",
                        "“{name}” is past its deadline and not met. Naota will not extend it: "
                        "you decide."),
    "monitoring_lost": ("Naota thôi canh điều kiện bảo vệ của “{name}”. Trợ lý chạy lại thì kiểm "
                        "lại ngay.",
                        "Naota no longer watches the safeguards of “{name}”. They are checked at "
                        "once when the agent runs again."),
    "lost_agent_off": ("Lý do: Auto của trợ lý đang tắt.", "Reason: the agent's Auto is off."),
    "lost_agent_missing": ("Lý do: không thấy file của trợ lý.",
                           "Reason: the agent's file is gone."),
    "lost_agent_retired": ("Lý do: trợ lý đã bị xoá.", "Reason: the agent was deleted."),
    "lost_unassigned": ("Lý do: mục tiêu chưa có trợ lý.", "Reason: the goal has no agent."),
    "lost_other": ("Lý do: trợ lý hiện không được tự chạy.",
                   "Reason: the agent may not run by itself now."),
    "publish_drift": ("Bạn đã sửa file của “{name}” sau lần Naota ghi, nên Naota giữ nguyên file. "
                      "Naota tự xem lại định kỳ, bạn góp ý thì xem ngay.",
                      "You edited the file of “{name}” after Naota wrote it, so it stays as it is. "
                      "Naota checks again regularly, or at once if you give feedback."),
    "publish_existing": ("“{name}” chưa đăng được: file đã có sẵn từ trước nên Naota không ghi đè.",
                         "“{name}” is not published: the file already existed, so Naota did not "
                         "overwrite it."),
    "publish_changed": ("“{name}” chưa đăng được: file đã đổi nên Naota không ghi đè.",
                        "“{name}” is not published: the file has changed, so Naota did not "
                        "overwrite it."),
    "publish_kept": ("“{name}” chưa đăng được, Naota không ghi đè file nào.",
                     "“{name}” is not published. Naota overwrote nothing."),
    "publish_path": ("File: {path_link}", "File: {path_link}"),
    "publish_draft": ("Bản mới còn trong vùng làm việc.", "The new version is in the work area."),
    "method_changed": ("Naota đã đổi cách làm cho “{name}”. Bạn hoàn tác được.",
                       "Naota changed how it works on “{name}”. You can undo this."),
    "expired": ("“{name}” đã tự đóng vì kẹt {days} ngày. Muốn làm lại thì nhắn Naota.",
                "“{name}” closed by itself after being stuck for {days} days. Message Naota to "
                "start again."),
    "failed": ("Không làm được “{name}”.", "“{name}” could not be done."),
    "blocked_budget": ("“{name}” dừng vì hết lượt. Muốn làm tiếp, hãy tăng số lượt.",
                       "“{name}” stopped: no rounds left. Raise the limit to continue."),
    "blocked_rounds": ("Đã dùng {used}/{budget} lượt.", "{used} of {budget} rounds used."),
    "blocked_guard": ("Có điều kiện bảo vệ của “{name}” chưa kiểm được. Khi chưa biết, Naota không "
                      "đăng và không báo xong. Bạn kiểm giúp điều kiện này.",
                      "A safeguard of “{name}” could not be checked. Until it is known, Naota "
                      "neither publishes nor reports success. Please look at it."),
    "blocked_engine": ("“{name}” dừng vì model việc nền không chạy được. Vào trang Mô hình đổi "
                       "model việc nền rồi bấm Thử lại. Để vậy thì mục tiêu tự đóng sau 3 ngày.",
                       "“{name}” stopped: the background model cannot run. Change it on the Models "
                       "page, then press Retry. Left alone, the goal closes after 3 days."),
    "blocked_final": ("“{name}” gặp lỗi và Naota thôi tự thử. Bạn góp ý thì làm lại.",
                      "“{name}” hit an error and Naota stopped retrying. Give feedback to try "
                      "again."),
    "blocked_later": ("“{name}” gặp lỗi. Naota sẽ tự thử lại sau.",
                      "“{name}” hit an error. Naota will try again later."),
    "blocked_error": ("Lỗi: {error}", "Error: {error}"),
}
