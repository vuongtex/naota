"""Every sentence the owner can read from the team room, in one table.

Each key holds a (Vietnamese, English) pair with named slots. The caller hands in
`pick(vi, en)`; nothing here or elsewhere knows which language is in use.
"""

WORDS = {
    # sending
    'empty': (
        'tin trống',
        'The message is empty'),
    'no_client_id': (
        'thiếu client_msg_id',
        'client_msg_id is missing'),
    'archived': (
        'Nhóm đã lưu trữ, không gửi tin được',
        'The team is archived'),
    'no_session': (
        'phiên trò chuyện của nhóm không còn (kho phiên đã khôi phục về bản cũ)',
        'the team\'s chat session is gone (the session store was restored to an older copy)'),
    'no_team': (
        'Không có nhóm này',
        'Team not found'),
    'too_many': (
        'Mỗi tin gắn tối đa {max} người (@)',
        'One message can mention at most {max} people (@)'),
    'gone_names': (
        '{names} không còn trong nhóm nên không trả lời tin này',
        '{names} left the team, so they do not answer this message'),
    "someone_gone": ("một trợ lý đã xoá", "a deleted assistant"),
    'files_full': (
        '{n} file chưa vào được team: team đã đủ {max} tài liệu. Gỡ bớt tài liệu ở tab Thông tin rồi gửi lại.',
        '{n} file(s) did not get into the team: it already holds {max} documents. Remove some in the Info tab, then send again.'),
    'files_lost': (
        '{n} file chưa vào được team (file không còn ở chỗ tải lên). Chọn lại file rồi gửi lại.',
        '{n} file(s) did not get into the team (the upload is no longer there). Pick the file again and resend.'),
    # chat turn effects
    'job_no_title': (
        'Mở việc cần tiêu đề, đã bỏ',
        'Opening a job needs a title, skipped'),
    'job_not_owner': (
        'Chỉ mở việc khi trả lời tin của chủ nhóm, đã bỏ',
        'A job is only opened when answering the owner, skipped'),
    "job_late": ("Câu này tới muộn, tin đã có lượt trả lời khác, nên không mở việc.", "This answer came late and another try is answering, so no job was opened."),
    'job_quota': (
        'Hôm nay nhóm đã tự mở đủ số việc cho phép (Giới hạn của team), chủ nhóm giao việc để chạy tiếp',
        'The team already opened as many jobs as allowed today (Team limits); the owner can give the job'),
    "job_quota_off": ("Team đang tắt tự mở việc, nên việc này chưa mở.", "Self-opened jobs are off for this team, so this one was not opened."),
    "job_already": ("Tin này đã có việc rồi, không mở thêm.", "This message already has a job, so no second one was opened."),
    'job_opened': (
        '{name} đã mở việc "{title}". Trưởng nhóm sẽ lập kế hoạch và giao người.',
        '{name} opened the job "{title}". The leader will plan it and assign people.'),
    "one_proposal": ("Mỗi lượt chỉ một đề xuất việc, phần thừa bị bỏ.", "Only one job proposal per turn; the rest was dropped."),
    'not_proposal': (
        'tin này không phải đề xuất việc',
        'this message is not a job proposal'),
    'proposal_rejected': (
        'đề xuất này đã bị bác',
        'this proposal was already rejected'),
    'proposal_taken': (
        'đề xuất này đã thành việc',
        'this proposal already became a job'),
    'calls_owner': (
        '{name} gọi bạn trong nhóm "{team}": {text}',
        '{name} called you in team "{team}": {text}'),
    # retry
    "retry_none": ("Tin này không có lượt nào để thử lại.", "There is nothing to retry on this message."),
    'retry_no_leader': (
        'nhóm chưa có phó nhóm',
        'the team has no leader yet'),
    'retry_gone': (
        'Người này không còn trong nhóm',
        'This person is no longer in the team'),
    'msg_missing': (
        'Không có tin này trong nhóm',
        'No such message in this team'),
    'search_short': (
        'câu tìm cần ít nhất 2 ký tự',
        'search needs at least 2 characters'),
    # turn notes and errors
    'own_model_off': (
        'Model riêng của trợ lý ({own}) chưa dùng được: {why}. Lượt này chạy bằng {used}.',
        'The assistant\'s own model ({own}) is not usable: {why}. This turn runs on {used}.'),
    "main_model_off": ("Model chính {main} chưa dùng được ({why}), lượt này chạy bằng {used}.", "Main model {main} is not usable ({why}); this turn ran on {used}."),
    'kind_unsupported': (
        'chưa chạy được lượt nhóm chỉ chữ (còn công cụ native không tắt riêng được)',
        'cannot run text-only team turns (some of its own tools cannot be switched off)'),
    "account_switched": ("Tài khoản {old} đã hết lượt nên chuyển sang {new}.", "Account {old} is out of quota, switched to {new}."),
    "not_locked": ("Model {used} chưa khoá được công cụ nên lượt này không chạy.", "Model {used} could not lock its tools, so this turn did not run."),
    'tool_in_text': (
        'engine gọi công cụ trong lượt chỉ chữ',
        'the engine called a tool in a text-only turn'),
    'gate_ask_others': (
        'Bước này chưa chạy. Ở trang Cộng sự, đổi model của {name} sang {others} rồi bấm Thử lại. Lý do: nhóm ở quyền \'cần duyệt\' mà {why}.',
        'This step did not run. On the Partners page, switch {name} to one of {others}, then press Try again. Why: the team needs approvals and {why}.'),
    'gate_ask_none': (
        'Bước này chưa chạy. Chưa có model nào đã kết nối chạy được quyền này: kết nối Claude Code hoặc một API key ở trang Models, rồi đổi model của {name} ở trang Cộng sự và bấm Thử lại. Lý do: nhóm ở quyền \'cần duyệt\' mà {why}.',
        'This step did not run. No connected model can run it with approvals: connect Claude Code or an API key on the Models page, switch {name} on the Partners page, then press Try again. Why: the team needs approvals and {why}.'),
    "gate_nobody": ("chưa có model nào đang nối", "none connected"),
    'gate_failed': (
        'Không mở được cổng duyệt của nhóm nên bước có công cụ không chạy: {why}',
        'The team\'s approval gate could not open, so the step with tools did not run: {why}'),
    'ceiling_unknown': (
        'Không kiểm được trần lượt chung của máy chủ',
        'The shared turn ceiling of the server could not be checked'),
    'no_answer': (
        'engine không trả câu trả lời cuối',
        'the engine gave no final answer'),
    'timed_out': (
        'quá {minutes} phút chưa có câu trả lời',
        'no answer after {minutes} minutes'),
    'blocks_only': (
        '(không có nội dung)',
        '(no content)'),
    'bad_block': (
        'Khối NAOTA_TEAM hỏng (không đọc được JSON), đã bỏ',
        'Malformed NAOTA_TEAM block, skipped'),
    'op_unknown': (
        'Câu trả lời có một lệnh Naota không hỗ trợ, đã bỏ',
        'The answer had a command Naota does not support, skipped'),
    'op_refused': (
        'Lệnh \'{op}\' không dùng được ở lượt này, đã bỏ',
        'The command \'{op}\' cannot be used in this turn, skipped'),
    'op_extra': (
        'Mỗi lượt tối đa {max} lệnh \'{op}\', đã bỏ phần thừa',
        'At most {max} \'{op}\' commands per turn, the rest was skipped'),
    "op_bad_target": ("Lệnh {op} trỏ tới tin không hợp lệ nên bị bỏ.", "The command {op} points at an invalid message and was dropped."),
    "op_failed": ("Lệnh {op} chưa ghi được.", "The command {op} could not be saved."),
    'ask_peer_gone': (
        'Lệnh \'ask_peer\' không trỏ tới một đồng đội khác trong nhóm, đã bỏ',
        '\'ask_peer\' does not point at another teammate, skipped'),
    'ask_peer_self': (
        'Lệnh \'ask_peer\' không trỏ tới một đồng đội khác trong nhóm, đã bỏ',
        '\'ask_peer\' does not point at another teammate, skipped'),
    'ops_not_applied': (
        'Lượt này mất quyền giữ trợ lý hoặc việc giữa chừng nên kết quả không được áp dụng',
        'This turn lost its hold on the assistant or the job, so its result was not applied'),
    'lesson_failed': (
        'Không ghi được bài học của lượt',
        'The lesson of this turn could not be saved'),
    # jobs
    'job_blocked_line': (
        'Việc "{title}" đang dừng: {reason}',
        'The job "{title}" has stopped: {reason}'),
    'job_blocked_letter': (
        'Việc nhóm "{title}" bị chặn: {reason}',
        'The team job "{title}" is blocked: {reason}'),
    'why_no_leader': (
        'Nhóm chưa có phó nhóm',
        'The team has no leader yet'),
    'why_assignee_removed': (
        'Người được giao đã rời nhóm',
        'The assigned person left the team'),
    'why_plan_broken': (
        'Kế hoạch giao việc cho người không có trong nhóm, hoặc lệnh giao việc hỏng cú pháp, nên chưa giao được cho ai',
        'The plan gave work to people outside the team, or its assignment command was malformed, so no work was assigned'),
    'why_steps_left': (
        'Chưa xong: còn {n} bước chưa chạy, nên việc chưa được đánh dấu hoàn thành. Bấm chạy tiếp để làm nốt.',
        'Not finished: {n} step(s) have not run, so the job is not marked done. Resume it to finish.'),
    'why_no_result': (
        'Không còn bước nào để chạy',
        'No step is left to run'),
    'why_reported': (
        '{name} báo bước chưa làm được: {text}',
        '{name} reports the step could not be done: {text}'),
    'why_error': (
        'Trợ lý gặp lỗi khi làm: {text}',
        'The assistant hit an error: {text}'),
    'why_internal': (
        'Lỗi nội bộ khi chạy việc: {text}',
        'Internal error while running the job: {text}'),
    'why_no_progress': (
        'Hai lần liền trợ lý không làm ra gì mới',
        'Twice in a row the assistant made nothing new'),
    'why_cap_task_turns': (
        'Việc đã dùng hết số lần trả lời cho phép',
        'The job used all the replies it may have'),
    'why_cap_daily_turns': (
        'Nhóm đã dùng hết số lần trả lời hôm nay',
        'The team used all its replies for today'),
    'why_cap_task_steps': (
        'Việc đã dùng hết {limit} bước cho phép',
        'The job used all {limit} steps it may have'),
    'why_ceiling': (
        'Máy chủ đã dùng hết trần lượt chung do chủ máy đặt (NAOTA_RESONANCE_CALL_CEILING)',
        'The server used up the shared turn ceiling its owner set (NAOTA_RESONANCE_CALL_CEILING)'),
    'why_busy': (
        '{name} bận ở nhóm khác quá lâu',
        '{name} was busy in another team for too long'),
    'why_lost_hold': (
        '{name} mất quyền giữ nhiều lần liên tiếp, đã dừng',
        '{name} lost the hold several times in a row, stopped'),
    "why_waiting_owner": ("đang chờ bạn quyết trên thẻ duyệt.", "waiting for your decision on the approval card."),
    'why_restart_off': (
        'Máy chủ khởi động lại giữa chừng nên bước đang làm bị dừng',
        'The server restarted in the middle of this step, so the step stopped'),
    'why_restart_unclear': (
        'Máy chủ khởi động lại đúng lúc bước này đang làm một việc ra ngoài, chưa rõ đã xong chưa: {actions}. Kiểm tra rồi bấm Làm tiếp',
        'The server restarted while this step was doing something outside, and it is unclear whether it went through: {actions}. Check it, then press Continue'),
    'why_restart_often': (
        'Máy chủ đã khởi động lại {n} lần giữa cùng một bước, nên Naota không tự chạy lại nữa',
        'The server restarted {n} times in the middle of the same step, so Naota stopped running it again'),
    'retry_wait': (
        '{name} gặp lỗi tạm thời ({text}). Tự chạy lại lúc {at} (lần {n}/{max}).',
        '{name} hit a temporary error ({text}). Running again on its own at {at} (attempt {n}/{max}).'),
    'retry_wait_plan': (
        'Gói {plan} hết lượt. Tự chạy lại bước của {name} lúc {at} (lần {n}/{max}). {reset}',
        'The {plan} plan is out of quota. {name}\'s step runs again on its own at {at} (attempt {n}/{max}). {reset}'),
    'job_resumed': (
        'Máy chủ vừa khởi động lại. Việc "{title}" tự làm tiếp bước đang dở.',
        'The server just restarted. The job "{title}" carries on with the step it was in.'),
    'caps_extended_task_turns': (
        'Chủ nhóm cho việc "{title}" thêm {added} lần trả lời.',
        'The owner gave the job "{title}" {added} more replies.'),
    'caps_extended_daily_turns': (
        'Chủ nhóm cho nhóm thêm {added} lần trả lời hôm nay để làm tiếp "{title}".',
        'The owner gave the team {added} more replies today to go on with "{title}".'),
    'caps_extended_task_steps': (
        'Chủ nhóm cho việc "{title}" thêm {added} bước.',
        'The owner gave the job "{title}" {added} more steps.'),
    'remind': (
        'Việc nhóm "{title}" vẫn đang chờ bạn xử lý: {reason}',
        'The team job "{title}" is still waiting for you: {reason}'),
    'job_missing': (
        'Không có việc này trong nhóm',
        'No such job in this team'),
    'job_ended': (
        'Việc đã kết thúc',
        'The job has already ended'),
    'queue_changed': (
        'Hàng đợi vừa thay đổi',
        'The queue just changed'),
    'not_queued': (
        'Việc này không còn ở hàng chờ',
        'This job is no longer waiting'),
    'amend_empty': (
        'Thiếu nội dung sửa',
        'The change is empty'),
    'answer_empty': (
        'Gõ câu trả lời trước khi gửi',
        'Type your answer first'),
    'not_waiting': (
        'Việc này không còn chờ câu trả lời; tải lại để xem trạng thái mới',
        'This job no longer waits for an answer; reload to see where it stands'),
    'not_blocked': (
        'Việc không ở trạng thái bị chặn',
        'The job is not blocked'),
    'card_decides': (
        'Việc này đang chờ quyết định trên thẻ duyệt; hãy duyệt, sửa yêu cầu hay huỷ việc',
        'This job waits for a decision on its approval card; decide, edit or cancel the job'),
    'not_capped': (
        'Việc không bị chặn vì hết lượt',
        'The job is not blocked by a limit'),
    'bad_action': (
        'Thao tác không hợp lệ',
        'Invalid action'),
    'plan_dropped_agent': (
        '\'{who}\' không phải thành viên đang hoạt động của nhóm, đã bỏ',
        '\'{who}\' is not an active member of the team, skipped'),
    "plan_dropped_brief": ("Bỏ một phần vì không ghi phải làm gì.", "Dropped a part that said nothing to do."),
    'plan_dropped_after': (
        'Phần \'{ref}\' không có ở trên phần \'{part}\', đã bỏ điều kiện chờ đó',
        'Part \'{ref}\' is not above part \'{part}\', so that wait was dropped'),
    "help_refused_self": ("Không nhờ chính mình được, nên bỏ lời nhờ.", "Nobody can ask themselves for help, so the request was dropped."),
    'help_refused_gone': (
        'Người được nhờ không phải thành viên khác đang hoạt động, đã bỏ',
        'The person asked is not another active member, skipped'),
    'help_refused_loop': (
        'Không nhờ ngược trong cùng một việc: người được nhờ đang chờ bạn, đã bỏ',
        'No asking back inside one job: that person is waiting for you, skipped'),
    'help_refused_depth': (
        'Đã tới độ sâu nhờ hỗ trợ tối đa ({max}), không nhờ tiếp được',
        'Help is at its deepest level ({max}) and cannot go further'),
    "help_refused_empty": ("Lời nhờ không có câu hỏi nên bị bỏ.", "The help request had no question and was dropped."),
}


def say(pick, key, **slots):
    vi, en = WORDS[key]
    return pick(vi, en).format(**slots)
