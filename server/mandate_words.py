"""Every sentence a mandate says about an opportunity, in both languages."""
from mandate_spec import path_parts

# No path on a stock Windows is longer, so a file always keeps its name; long errors stay on one card.
VALUE_CHARS = 260

_LABEL = {
    "file_changed": ("tài liệu trong thư mục được giao thay đổi", "documents in an assigned folder changed"),
    "job_failed": ("việc Kanban của bộ não bị lỗi hay bị chặn", "a Kanban job of this brain failed or is blocked"),
    "test_failing": ("lệnh kiểm tra đang báo lỗi", "a check command is failing"),
    "connection_down": ("kết nối được giao đang lỗi", "an assigned connection is failing")}
_BENEFIT = {
    "file_changed": ("cập nhật kịp theo dữ liệu mới", "keep up with the new data"),
    "job_failed": ("gỡ việc đang kẹt trước khi ảnh hưởng tiếp", "free the stuck job before it holds up more"),
    "test_failing": ("sửa lỗi trước khi tới tay khách", "fix the fault before it reaches customers"),
    "connection_down": ("khôi phục nguồn dữ liệu của nhóm", "restore the team's source of data")}


def clip(text):
    return text if len(text) <= VALUE_CHARS else text[:VALUE_CHARS - 1].rstrip() + "…"


def cut(value):
    """One line, of a length that fits in a sentence."""
    return clip(" ".join(str(value or "").split()))


def with_error(text, error):
    """'text: error', without a dangling colon when nobody said what went wrong."""
    return f"{text}: {cut(error)}" if cut(error) else text


def folder_name(ref):
    return "/".join(path_parts(ref)) or ref


def reason(kind, detail, outcome, pick):
    """detail: (vi, en)."""
    return pick(f"{_LABEL[kind][0]}: {detail[0]}. Gắn với mục tiêu: {cut(outcome)}",
                f"{_LABEL[kind][1]}: {detail[1]}. For the mandate: {cut(outcome)}")


def benefit(kind, pick):
    return pick(*_BENEFIT[kind])


def job_title(opp, pick):
    label = pick(*_LABEL[opp["kind"]])
    return pick("[Mục tiêu]", "[Mandate]") + f" {label[:1].upper()}{label[1:]}: {cut(opp['ref'])}"


def job_body(opp, scope, pick):
    proof = "".join(f"- {line}\n" for line in opp["evidence"])
    seen = f"({opp['source']}:{opp['ref']} @ {opp['version_key']})"
    version, look, opp_id = opp["mandate_version"], opp["observation_id"], opp["opp_id"]
    return pick(
        f"{opp['reason']}\n\nLợi ích dự kiến: {opp['benefit']}.\nPhạm vi được giao: {scope or '(theo mục tiêu)'}\n"
        f"Bằng chứng:\n{proof}\nDấu vết: mục tiêu v{version} -> quan sát #{look} -> cơ hội {opp_id} {seen}.",
        f"{opp['reason']}\n\nExpected benefit: {opp['benefit']}.\nAssigned scope: {scope or '(as the mandate says)'}\n"
        f"Evidence:\n{proof}\nTrace: mandate v{version} -> observation #{look} -> opportunity {opp_id} {seen}.")


def job_line(opp, waiting, pick):
    """The chat line about a job just opened."""
    title = job_title(opp, pick)
    return pick(f"Mục tiêu phòng ban mở việc \"{title}\"{' (chờ bạn duyệt)' if waiting else ''}. Lý do: {opp['reason']}",
                f"The team mandate opened the job \"{title}\"{' (waiting for your approval)' if waiting else ''}."
                f" Reason: {opp['reason']}")
