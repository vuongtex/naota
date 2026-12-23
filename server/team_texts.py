"""Every sentence of the team units, looked up by key as (Vietnamese, English).

Tool answers (`tool.*`) are read by a model and are always taken in Vietnamese. The pure
checker keeps its own table, because that file must load alone.
"""

TEXTS = {
    # teams
    'team.missing': (
        'Không có nhóm này',
        'Team not found'),
    "team.not_text": ("Mục {field} phải là chữ.", "{field} must be text."),
    'team.name_empty': (
        'Thiếu tên nhóm',
        'Team name is required'),
    "team.name_long": ("Tên team tối đa {top} ký tự.",
                       "A team name can hold {top} characters at most."),
    "team.description_long": ("Mô tả team tối đa {top} ký tự.",
                              "A team description can hold {top} characters at most."),
    'team.no_members': (
        'Chọn ít nhất một trợ lý',
        'Pick at least one assistant'),
    "team.members_kind": ("Danh sách trợ lý không đọc được.",
                          "The list of agents cannot be read."),
    'team.unknown_agents': (
        'Không có trợ lý: {slugs}',
        'No such assistant: {slugs}'),
    'team.status': (
        'trạng thái nhóm không hợp lệ',
        'the team status is not valid'),
    'team.avatar': (
        'Ảnh team không hợp lệ, tải lại ảnh.',
        'Invalid team picture, upload it again.'),
    'team.tags_kind': (
        'nhãn phải là một danh sách chữ',
        'tags must be a list of words'),
    'team.archive_first': (
        'chỉ xoá được nhóm đã lưu trữ, hãy lưu trữ nhóm trước',
        'only an archived team can be deleted, archive it first'),
    'team.still_running': (
        'nhóm còn lượt đang chạy, đợi lượt xong rồi xoá',
        'the team still has a turn running, delete it once that is over'),
    'team.work_mode': (
        'Quyền làm việc không hợp lệ',
        'Invalid work mode'),
    'team.mode_gated': (
        'Chủ nhóm đặt lại: hành động ra ngoài của nhóm phải chờ duyệt.',
        'The owner set it back: outside actions of the team wait for approval.'),
    'team.mode_full': (
        'Chủ nhóm cho nhóm tự làm hành động ra ngoài, không cần hỏi từng bước.',
        'The owner lets the team act outside without asking at every step.'),
    'member.missing': (
        'Không có thành viên: {ref}',
        'No such member: {ref}'),
    # limits
    'caps.not_object': (
        'trần phải là một bảng tên trần và giá trị',
        'limits must be a table of names and values'),
    'caps.unknown': (
        'trần không có hoặc do máy chủ cố định, không đổi được: {name}',
        'no such limit, or it is fixed by the server: {name}'),
    'caps.not_number': (
        'trần {name} phải là số',
        'limit {name} must be a number'),
    'caps.range': (
        'trần {name} phải từ 0 tới {top}',
        'limit {name} must be between 0 and {top}'),
    'caps.no_unlimited': (
        'trần {name} không có lựa chọn Không giới hạn',
        'limit {name} cannot be unlimited'),
    # addresses
    'http.no_brain': (
        'Không tìm thấy brain',
        'Brain not found'),
    "http.busy": ("Dữ liệu team đang bận, thử lại sau vài giây.",
                  "The team data is busy, try again in a few seconds."),
    "http.broken": ("Máy chủ gặp lỗi, việc này chưa làm được.",
                    "The server hit an error and could not do this."),
    'task.missing': (
        'Không có việc này trong nhóm',
        'No such job in this team'),
    # agent profiles
    "agent.name_empty": ("Trợ lý cần có tên.", "The agent needs a name."),
    "agent.prompt_empty": ("Lời dặn không được để trống.", "The instructions cannot be empty."),
    "agent.missing": ("Không có trợ lý \"{slug}\".", "There is no agent \"{slug}\"."),
    "agent.unreadable": ("Hồ sơ của \"{slug}\" không đọc được phần đầu, sửa sẽ làm mất tên và vai. "
                         "Hãy mở file hồ sơ sửa lại phần đầu trước.",
                         "The profile of \"{slug}\" has no readable header; editing it would lose "
                         "its name and role. Repair the header first."),
    "agent.provider": ("Chưa nối nhà cung cấp \"{provider}\". Dùng được: {known}.",
                       "The provider \"{provider}\" is not connected. Available: {known}."),
    # quality settings
    'quality.refused': (
        'Thiết lập chất lượng chưa hợp lệ',
        'The quality setting is invalid'),
    'quality.invalid_policy': (
        'Chính sách không hợp lệ',
        'Invalid quality policy'),
    'quality.invalid_enabled': (
        'Trạng thái phải là bật hoặc tắt',
        'Enabled must be a boolean'),
    'quality.invalid_cost_behavior': (
        'Chi phí chỉ dùng để theo dõi',
        'Cost behavior must be observe_only'),
    'quality.invalid_limit_migration': (
        'Cách chuyển giới hạn không hợp lệ',
        'Invalid limit migration'),
    'quality.limit_migration_required': (
        'Chọn giữ hoặc chuyển các giới hạn cũ một lần',
        'Choose whether to retain or observe legacy limits once'),
    'quality.invalid_reference': (
        'Mức tham khảo phải là số hữu hạn không âm',
        'Reference must be a finite non-negative number'),
    'quality.expected_version_required': (
        'Cần phiên bản mẫu đang xem',
        'Expected template version is required'),
    'quality.version_conflict': (
        'Mẫu đã thay đổi, hãy tải lại',
        'Template changed, reload it'),
    # acceptance
    'acceptance.refused': (
        'Tiêu chí chưa hợp lệ',
        'Criteria are not valid'),
    'acceptance.over': (
        'Tiêu chí chưa hợp lệ: việc đã kết thúc hay không thuộc nhóm này',
        'Criteria are not valid: the job has ended or is not in this team'),
    'acceptance.decide_first': (
        'Tiêu chí chưa hợp lệ: việc đang được kiểm hay chờ bạn xác nhận; quyết trên thẻ trước',
        'Criteria are not valid: the job is being checked or waits for you; decide on the card first'),
    'acceptance.set': (
        'Chủ nhóm đã đặt tiêu chí nghiệm thu cho việc này.',
        'The owner set acceptance criteria for this job.'),
    'acceptance.busy': (
        'Đang kiểm sản phẩm theo tiêu chí nghiệm thu',
        'Checking the product against the acceptance criteria'),
    'acceptance.wait': (
        'Chờ bạn xác nhận nghiệm thu sản phẩm',
        'Waiting for you to accept the product'),
    'acceptance.failed_short': (
        'Sản phẩm chưa đạt tiêu chí nghiệm thu sau các vòng sửa',
        'The product did not meet the acceptance criteria after the fix rounds'),
    'acceptance.lost': (
        'Thiếu hợp đồng đã gắn cho việc',
        'The bound acceptance contract is missing'),
    'acceptance.cap': (
        'Việc đã dùng hết số bước cho phép',
        'The job reached its step limit'),
    'acceptance.fixing': (
        'Nghiệm thu chưa đạt (vòng sửa {round}/{rounds}):\n{lines}',
        'Acceptance not passed (fix round {round}/{rounds}):\n{lines}'),
    'acceptance.review': (
        'Nghiệm thu chờ bạn xác nhận:\n{lines}',
        'Acceptance waits for you to confirm:\n{lines}'),
    'acceptance.failed': (
        'Nghiệm thu chưa đạt, đã hết vòng sửa:\n{lines}',
        'Acceptance not passed, no fix round left:\n{lines}'),
    'acceptance.review_letter': (
        'Nhóm "{team}" chờ bạn nghiệm thu: {title}',
        'Team "{team}" waits for your acceptance: {title}'),
    'acceptance.failed_letter': (
        'Việc nhóm "{title}" chưa đạt nghiệm thu',
        'The team job "{title}" did not pass acceptance'),
    'acceptance.passed': (
        'Nghiệm thu đạt:\n{lines}',
        'Acceptance passed:\n{lines}'),
    'acceptance.accept': (
        'Chủ nhóm xác nhận nghiệm thu đạt.',
        'The owner accepted the result.'),
    'acceptance.reject': (
        'Chủ nhóm chưa nghiệm thu:',
        'The owner requested changes:'),
    "acceptance.fix_brief": (
        "Kết quả vừa rồi CHƯA ĐẠT nghiệm thu. Sửa đúng các mục sau, giữ phần đã đạt:\n{lines}",
        "The last result did NOT pass. Fix exactly these items, keep what passed:\n{lines}"),
    "acceptance.reject_brief": ("Chủ xem rồi và CHƯA NHẬN. Cần sửa:\n{note}",
                                "The owner looked and did NOT accept. To fix:\n{note}"),
    "acceptance.last_result": ("Kết quả vừa rồi:", "The last result:"),
    "acceptance.the_message": ("Tin kết quả", "The result message"),
    "verdict.pass": ("đạt", "passed"),
    "verdict.fail": ("chưa đạt", "not passed"),
    "verdict.unknown": ("chưa rõ", "unclear"),
    'check.isolation': (
        'Chưa có môi trường kiểm độc lập bảo vệ bộ kiểm và dữ liệu mẫu; cần chủ xem kết quả',
        'An isolated checker and fixture environment is unavailable; owner review is required'),
    'check.script_changed': (
        'Bộ kiểm đã thay đổi: {path}',
        'Checker changed: {path}'),
    'check.not_run': (
        'lệnh không chạy',
        'the command did not run'),
    "check.timeout": ("Lệnh kiểm chạy quá giờ.", "The check command ran out of time."),
    "check.exit": ("Lệnh kiểm báo lỗi, mã {code}.", "The check command failed with code {code}."),
    'check.no_message': (
        'Thiếu tin kết quả đã lưu',
        'Stored result message is missing'),
    "check.empty_message": ("Tin kết quả trống.", "The result message is empty."),
    "check.other_version": ("File {path} không đúng bản mong đợi.",
                            "The file {path} is not the expected version."),
    'check.source_changed': (
        'Nguồn đã thay đổi: {path}',
        'Source snapshot changed: {path}'),
    "check.broken": ("Chưa kiểm được vì gặp lỗi, nhờ bạn xem.",
                     "The check hit an error, please look."),
    # decisions
    'decide.not_found': (
        'Việc này chưa có tiêu chí nghiệm thu',
        'This job has no acceptance criteria'),
    'decide.bad_decision': (
        'Quyết định không hợp lệ',
        'Invalid decision'),
    'decide.not_waiting': (
        'Việc không ở bước chờ nghiệm thu',
        'The job is not waiting for acceptance'),
    'decide.stale_card': (
        'Thẻ này đã cũ, xem thẻ nghiệm thu mới nhất',
        'This card is out of date; see the latest one'),
    'decide.note_required': (
        'Ghi điều cần sửa',
        'Say what should change'),
    "decide.objective_failed": ("Còn mục chắc chắn chưa đạt nên chưa nhận được.",
                                "Something clearly did not pass, so it cannot be accepted yet."),
    'decide.product_changed': (
        'Sản phẩm đã đổi sau lần kiểm, cần kiểm lại',
        'The product changed after the check'),
    "decide.snapshot_required": ("Trang đang mở là bản cũ. Hãy tải lại trang rồi quyết.",
                                 "This page is out of date. Reload it, then decide."),
    "decide.decision_key_conflict": ("Lần bấm này đã được dùng cho một quyết định khác.",
                                     "This click was already used for another decision."),
    # dispatch
    "dispatch.not_allowed": ("Chỉ chủ mới giao được việc cho team. Hãy tự làm phần việc của mình.",
                             "Only the owner can give a team work."),
    "dispatch.empty": ("Thiếu nội dung việc. Ghi việc cần làm vào objective.",
                       "Say what the job is."),
    "dispatch.too_long": ("Nội dung việc tối đa {top} ký tự. Hãy rút gọn, hoặc để vào một file.",
                          "A job can hold {top} characters at most."),
    "dispatch.archived": ("Team đã lưu trữ nên không nhận việc. Chủ muốn thì mở lại team trước.",
                          "The team is archived and takes no work. Unarchive it first."),
    "dispatch.no_leader": ("Team chưa có trưởng nhóm. Nêu người nhận ở assignee, "
                           "hoặc đặt trưởng nhóm trước.",
                           "The team has no leader. Name an assignee, or set a leader first."),
    # reports
    'report.head': (
        'Nhóm {team} báo về việc "{title}":',
        'Team {team} on the job "{title}":'),
    "report.id": ("Mã việc: {task}", "Job id: {task}"),
    'report.done': (
        'Nhóm báo xong (nhóm này không bật nghiệm thu, nên chưa có ai xác nhận đạt).',
        'The team reports done (this team has no acceptance check, so nobody confirmed a pass).'),
    'report.done_pass': (
        'XONG và ĐẠT nghiệm thu.',
        'DONE and PASSED acceptance.'),
    'report.done_unverified': (
        'Nhóm báo xong, nhưng nghiệm thu CHƯA xác nhận đạt.',
        'The team reports done, but acceptance has NOT confirmed a pass.'),
    'report.cancelled': (
        'Đã huỷ.',
        'Cancelled.'),
    'report.cancelled_why': (
        'Đã huỷ: {why}',
        'Cancelled: {why}'),
    'report.acceptance_failed': (
        'Nghiệm thu KHÔNG đạt, việc dừng.',
        'Acceptance FAILED, the job stopped.'),
    'report.acceptance_failed_why': (
        'Nghiệm thu KHÔNG đạt, việc dừng: {why}',
        'Acceptance FAILED, the job stopped: {why}'),
    'report.needs_owner': (
        'Đang chờ chủ quyết trên thẻ việc ở trang Nhóm (Naota không tự duyệt thay).',
        'Waiting for the owner on the job card in Teams (Naota never approves for you).'),
    'report.needs_owner_why': (
        'Đang chờ chủ quyết trên thẻ việc ở trang Nhóm (Naota không tự duyệt thay): {why}',
        'Waiting for the owner on the job card in Teams (Naota never approves for you): {why}'),
    'report.blocked': (
        'Việc bị chặn.',
        'The job is blocked.'),
    'report.blocked_why': (
        'Việc bị chặn: {why}',
        'The job is blocked: {why}'),
    'report.card': (
        'Mở trang Nhóm, nhóm {team}, tab Việc để quyết trên thẻ.',
        'Open the Teams page, team {team}, Jobs tab, and decide on the card.'),
    "report.result": ("Kết quả:", "Result:"),
    'report.where': (
        'Xem đủ ở trang Nhóm, nhóm {team}, tab Việc.',
        'Full detail on the Teams page, team {team}, Jobs tab.'),
    'report.correlation': (
        'Mã đối chiếu: {id}',
        'Correlation id: {id}'),
}

_TOOL = {
    "not_ready": "Phần team của máy chủ chưa sẵn sàng, thử lại sau ít phút.",
    "failed": "Chưa làm được, máy chủ gặp lỗi ({why}). Thử lại một lần; vẫn lỗi thì báo chủ.",
    "bad_op": "Không có op \"{op}\". Các op dùng được: {ops}.",
    "owner_only": "Công cụ này chỉ dành cho chủ.",
    "no_brain": "Chưa biết đang ở bộ não nào nên không làm. Hãy gọi lại từ một khung chat "
                "của bộ não.",
    "which_team": "Thiếu team. Ghi tên hay mã team vào team; op list cho biết các team.",
    "team_missing": "Không có team \"{ref}\". Dùng op list để xem các team "
                    "(include_archived true để thấy cả team lưu trữ).",
    "team_many": "Có nhiều team tên \"{ref}\", gọi lại bằng mã: {teams}.",
    "which_person": "Thiếu người. Ghi slug trợ lý vào slug hay member.",
    "person_missing": "Không thấy ai là \"{ref}\". Dùng op get hoặc list_agents để xem đúng slug.",
    "person_many": "Có nhiều người tên \"{ref}\", gọi lại bằng slug: {slugs}.",
    "status_active": "đang chạy",
    "status_paused": "tạm dừng",
    "status_archived": "đã lưu trữ",
    "leader": "trưởng nhóm",
    "main_model": "model chính",
    "team": "Team \"{name}\", mã {id}, {status}. Thành viên: {members}.",
    "about": "Mô tả: {text}",
    "more": "... còn {count} mục nữa.",
    "more_text": "... còn {count} ký tự nữa, xem đủ ở trang Team.",
    "no_teams": "Bộ não này chưa có team nào.",
    "no_agents": "Bộ não này chưa có trợ lý nào.",
    "created": "Đã lập team.{made}",
    "already": "Team này đã có từ lần gọi trước, không tạo thêm gì.",
    "new_agents": "Trợ lý mới: {slugs}.",
    "new_agent_name": "Mỗi mục trong new_agents phải có name. Chưa tạo gì cả.",
    "team_failed": "Trợ lý đã tạo ({slugs}) nhưng phần team chưa xong: {why} "
                   "Lần sau dùng lại các slug này, đừng tạo trợ lý mới.",
    "agent_created": "Đã tạo trợ lý, slug {slug}.",
    "leader_needs_team": "Muốn đặt làm trưởng nhóm thì phải nêu team.",
    "nothing_to_change": "Chưa có gì để đổi. Đưa name hoặc description.",
    "updated": "Đã đổi xong.",
    "no_leader": "Team giờ chưa có trưởng nhóm.",
    "archived": "Đã lưu trữ team. Các việc đang chờ, đang dở của team bị huỷ.",
    "unarchived": "Đã mở lại team. Việc đã huỷ không tự chạy lại.",
    "confirm_delete": "Xoá team \"{name}\" là mất hẳn. Chỉ gọi lại với confirm true khi chủ đã "
                      "nói rõ là xoá.",
    "deleted": "Đã xoá hẳn team \"{name}\" ({id}). Hồ sơ các trợ lý vẫn còn.",
    "model_set": "Trợ lý {slug} giờ dùng model {model}.",
    "model_main": "Trợ lý {slug} giờ dùng model chính.",
    "sent": "Đã giao cho team \"{name}\". Mã việc {task}, mã đối chiếu {correlation}, "
            "trạng thái {state}.",
    "sent_before": "Việc này đã giao từ trước, không tạo việc thứ hai. Team \"{name}\", mã việc "
                   "{task}, mã đối chiếu {correlation}, trạng thái {state}.",
    "report_here": "Xong việc kết quả tự báo về {where}, không cần ngồi chờ.",
    "report_inbox": "Xong việc kết quả tự báo về Naota của bộ não và hòm thư, không cần ngồi chờ.",
    "paused": "LƯU Ý: team đang tạm dừng, việc nằm chờ tới khi chủ bật lại team.",
    "not_yet_passed": "Team có nghiệm thu: làm xong CHƯA phải là đạt, còn một bước kiểm "
                      "hay chủ nhận nữa.",
    "which_job": "Thiếu mã việc. Ghi mã việc vào task, hoặc mã đối chiếu vào request_id.",
    "job_missing": "Team này không có việc \"{ref}\".",
    "job": "Việc \"{title}\", mã {task}, trạng thái {state}, mã đối chiếu {correlation}.",
    "job_unchecked": "Nghiệm thu: team không bật, chưa ai xác nhận đạt.",
    "job_passed": "Nghiệm thu: ĐẠT.",
    "job_not_passed": "Nghiệm thu: CHƯA xác nhận đạt.",
}
TEXTS.update({"tool." + key: (text, text) for key, text in _TOOL.items()})


def say(pick, key, **values):
    """The sentence in the language `pick` chooses; Vietnamese without it."""
    vi, en = TEXTS[key]
    return (pick(vi, en) if pick else vi).format(**values)


class TeamError(Exception):
    """A refusal. It carries a key; the words are chosen where it leaves the server."""

    def __init__(self, key, status=400, **values):
        super().__init__(key)
        self.key, self.status, self.values = key, status, values

    def __str__(self):
        return self.text()

    def text(self, pick=None):
        return say(pick, self.key, **self.values)

    def payload(self, pick):
        return {"ok": False, "error": self.text(pick)}
