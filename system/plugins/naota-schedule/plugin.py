"""naota_schedule: đặt, xem, sửa, huỷ việc theo lịch ngay trong khung chat (plugin đi kèm Naota).

Tool này để làm gì
==================
Người dùng nói "mỗi 2 tiếng quét đơn", "7h sáng nhắc doanh thu", "30 phút nữa gọi khách". Trước
khi có tool, bộ não phải tự viết file YAML hoặc gọi curl. Giờ chỉ cần một lời gọi tool, còn việc
cất vào đâu thì tool tự quyết theo kiểu lịch:

* Lặp theo KHOẢNG CÁCH ("120m", "2h", "mỗi 2 tiếng", "90 phút"): thành một file
  <brain>/Naota/loops/<slug>.md. Bộ chạy loop (self_improve.py) tự quét thư mục đó, nên tool chỉ
  cần ghi file. Không đi đường POST /loops vì đường ấy đòi phiên đăng nhập mà plugin trong tiến
  trình không có.
* Giờ CỐ ĐỊNH (cron 5 trường, "@daily", "mỗi sáng 7h") hoặc MỘT LẦN ("30 phút nữa", "8h30", đủ
  ngày giờ): gửi POST /reminders tới 127.0.0.1. Đường này được mở sẵn cho máy nội bộ không cần
  đăng nhập (_AUTH_LOCAL_EXACT trong main.py).

Mấy điều không tham số nào lách được
====================================
* Loop sinh ra từ chat luôn nằm ở trạng thái TẮT; chủ tự bật ở trang Việc. Mức quyền mặc định là
  full, model chỉ được hạ xuống auto hoặc suggest.
* Không biết brain nào (vault_root rỗng) thì trả lỗi ngay, không bao giờ rơi về Brain Default.
* Tên trùng một loop đã có thì từ chối, không ghi đè và không đẻ bản thứ hai: bộ chạy nhận loop
  theo tên file, hai file là hai loop cùng chạy.
* op=list luôn đọc đủ cả hai kho. Bỏ một kho là model nói "không có việc nào" trong khi việc vẫn
  nằm ở kho kia.
"""

from __future__ import annotations

import json
import os
import re
import string
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import schedule_words
import yaml


# ===================================================================================== giờ, đường
# Giờ Việt Nam, dùng khi plugin chạy lẻ ngoài server nên không có localefmt.
_GIO_VN = timezone(timedelta(hours=7))


def _tz():
    """Múi giờ cấu hình của server; chạy lẻ ngoài server thì coi là giờ Việt Nam (UTC+7)."""
    try:
        from localefmt import tz as server_tz

        return server_tz()
    except Exception:
        return _GIO_VN


def _today() -> str:
    return datetime.now(_tz()).strftime("%Y-%m-%d")


def _local_url(path: str) -> str:
    raw = os.getenv("NAOTA_PORT", "7777")
    port = int(raw) if str(raw).strip().isdigit() else 7777
    return f"http://127.0.0.1:{port}{path}"


# Mọi lời gọi về server chờ tối đa chừng này giây.
_HTTP_WAIT_S = 10

# Câu trả khi không biết đang ở brain nào. Không bao giờ đoán thay: rơi về Brain Default là ghi
# nhầm brain mà không ai hay.
_NO_BRAIN = "ERROR: không xác định được brain đang làm việc"


def _failed(what: str, exc: BaseException) -> str:
    """Câu lỗi chung của plugin: hỏng ở bước nào, kiểu lỗi Python và lời của lỗi đó."""
    return f"ERROR: {what}: {type(exc).__name__}: {exc}"


def _norm(value) -> str:
    """Chữ đã gọt: thành chuỗi, bỏ khoảng trắng hai đầu, viết thường."""
    return str(value or "").strip().lower()


# ============================================================================ đọc chuỗi lịch
def _strip_diacritics(text: str) -> str:
    """Chữ thường, không dấu, "đ" thành "d": cùng kiểu bỏ dấu mà self_improve dùng cho slug."""
    base = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    return "".join(c for c in base if unicodedata.category(c) != "Mn")


def _slugify_vn(name: str) -> str:
    """Tên việc (có dấu cũng được) thành tên file ascii; rỗng hết thì dùng 'viec'."""
    parts = re.findall(r"[a-z0-9]+", _strip_diacritics(name))
    return "-".join(parts) or "viec"


# Đơn vị thời gian (đã bỏ dấu) và số phút của một đơn vị.
_PHUT_MOI_DON_VI = {
    "m": 1, "p": 1, "min": 1, "minute": 1, "phut": 1,
    "h": 60, "gio": 60, "hour": 60, "tieng": 60,
    "ngay": 1440,
    "tuan": 7 * 1440,
    "thang": 30 * 1440,
}
# Regex thử các nhánh theo thứ tự viết, nên chữ dài phải đứng trước chữ ngắn trùng phần đầu
# ("minute" trước "min" trước "m", "phut" trước "p", "hour" trước "h"). Xếp theo độ dài giảm dần
# là đủ bảo đảm điều đó.
_DON_VI = "|".join(sorted(_PHUT_MOI_DON_VI, key=len, reverse=True))
_SO = r"\d+(?:[.,]\d+)?"

_RE_TU_GIO_NAY = re.compile(rf"({_SO})({_DON_VI})(?:nua|toi|sau)?")  # "30phutnua"
_RE_TRUONG_CRON = re.compile(r"[\dA-Za-z*/,\-]+")


def _so(raw: str) -> float:
    return float(raw.replace(",", "."))


def _is_cron(schedule: str) -> bool:
    """Macro bắt đầu bằng '@' hoặc đúng 5 trường cron (cron_util.py hiểu cả hai)."""
    text = (schedule or "").strip()
    fields = text.split()
    five_fields = len(fields) == 5 and all(_RE_TRUONG_CRON.fullmatch(f) for f in fields)
    return text.startswith("@") or five_fields


def _read(schedule: str):
    """Lịch lặp đọc được từ câu nói (schedule_words.Reading), None khi câu không nói chuyện lặp."""
    text = (schedule or "").strip()
    return None if _is_cron(text) else schedule_words.read(text)


# Câu nào không phải dạng chuẩn thì model gửi lại, dễ và chắc hơn máy đoán.
_SCHEDULE_FORMS = (
    "Gửi lại bằng cron 5 trường hoặc số + đơn vị. Ví dụ: '0 7 * * *' = 7h sáng mỗi ngày; '0 8 * * 1-6' "
    "= 8h, trừ chủ nhật; '30 21 * * 1,4' = 21h30 thứ hai và thứ năm; '0 8 1 * *' = 8h ngày 1 hàng "
    "tháng; '*/30 8-16 * * *' = mỗi 30 phút từ 8h đến 16h30; '120m' = cứ 2 tiếng; một lần thì "
    "'20:00' hoặc '2026-07-20 09:00'. Nhiều giờ khác nhau theo ngày thì gọi nhiều lần, mỗi lịch một "
    "lần. TỰ đổi theo đúng ý user, chỉ hỏi khi câu thiếu thông tin."
)


def _schedule_problem(schedule: str) -> str:
    """Câu trả lỗi khi lịch không phải dạng chuẩn, trống khi đọc được. Đoán giờ thì việc chạy sai cả
    tháng mới lộ."""
    reading = _read(schedule)
    if reading is None or reading.kind in (schedule_words.CRON, schedule_words.EVERY):
        return ""
    if reading.kind == schedule_words.ASK:
        return (
            f"ERROR: lịch '{schedule}' còn thiếu, chưa tạo hay sửa gì. HỎI user: {reading.why}? Rồi gọi "
            "lại với cron 5 trường, vd '0 19 * * *' = 7h tối mỗi ngày. KHÔNG tự đoán giờ."
        )
    return f"ERROR: không đọc chắc được lịch '{schedule}', chưa tạo hay sửa gì. {_SCHEDULE_FORMS}"


def _route_kind(schedule: str, notify_only: bool = False) -> str:
    """'loop' (lặp theo khoảng cách, thành file) hay 'reminder' (kho nhắc hẹn).

    Chỉ nhắc (notify_only) thì luôn là reminder, kể cả khi chuỗi trông như chu kỳ."""
    reading = None if notify_only else _read(schedule)
    return "loop" if reading is not None and reading.kind == schedule_words.EVERY else "reminder"


def _so_phut_chu_ky(schedule: str) -> float | None:
    """Số phút thô của một chu kỳ, None khi câu không phải "cứ bao lâu một lần"."""
    reading = _read(schedule)
    return reading.minutes if reading is not None and reading.kind == schedule_words.EVERY else None


def _start_note(schedule: str) -> str:
    """Dặn model nói thật khi câu có giờ bắt đầu, vì việc lặp theo khoảng cách không giữ giờ đó."""
    reading = _read(schedule)
    if reading is None or not reading.start_dropped:
        return ""
    return " Nói rõ: giờ bắt đầu không giữ được, việc đếm từ lúc bật."


def _interval_min(schedule: str) -> int | None:
    """Số phút giữa hai vòng của một loop, sàn 5 phút như bộ chạy (self_improve).

    '120m' và '2 tiếng' là 120, 'mỗi ngày' là 1440, 'mỗi tuần' 10080, 'mỗi tháng' 43200. Đọc không
    ra thì None, và nơi gọi PHẢI báo lỗi cho model hỏi lại: tự lấy một con số mặc định là có thể
    chạy mỗi 5 phút, tốn tiền và bắn tin Telegram thật liên tục."""
    minutes = _so_phut_chu_ky(schedule)
    return None if minutes is None else max(5, int(round(minutes)))


def _reminder_time_payload(schedule: str) -> dict:
    """Trường thời gian gửi kèm POST /reminders.

    Cron (hay lịch lặp nói bằng lời đổi ra cron) thì {'cron'}; "<số><đơn vị> [nữa|tới|sau]" thì
    {'delay_min'}; còn lại gửi nguyên chuỗi ở {'at'} cho reminders.resolve_due tự đọc ("8h30",
    "2026-07-20 09:00"...)."""
    text = (schedule or "").strip()
    if _is_cron(text):
        return {"cron": text}
    reading = _read(text)
    if reading is not None and reading.kind == schedule_words.CRON:
        return {"cron": reading.cron}
    rel = _RE_TU_GIO_NAY.fullmatch(_strip_diacritics(text).replace(" ", ""))
    if rel:
        return {"delay_min": _so(rel.group(1)) * _PHUT_MOI_DON_VI[rel.group(2)]}
    return {"at": text}


def _script_time_payload(schedule: str):
    """(trường thời gian, lỗi) cho việc chạy script.

    Lịch khoảng cách thì lặp bằng repeat_min, sàn chỉ 1 phút vì script không gọi model nên canh
    dày vẫn rẻ; lần đầu chạy sau đúng một chu kỳ. Lịch khác đi như nhắc hẹn thường."""
    if _route_kind(schedule) == "loop":
        minutes = _so_phut_chu_ky(schedule) or 0
        if minutes > 0:
            every = max(1, int(round(minutes)))
            return {"repeat_min": every, "delay_min": every}, ""
        return None, (
            f"ERROR: cannot read the interval '{schedule}' for a script job. Examples: '1m', "
            "'5 minutes', '2h'."
        )
    timing = _reminder_time_payload(schedule)
    return timing, ""


# ========================================================================== mức quyền, lời chốt
# Từ nhẹ tới nặng. Danh sách mức hợp lệ (schema, kiểm muc_quyen) lấy theo thứ tự của bảng này.
_LOOP_MODE_WORDS = {
    "suggest": "chỉ đọc rồi đề xuất",
    "auto": "chỉ ghi file nháp",
    "full": "toàn quyền, tự thao tác ra ngoài",
}
_LOOP_MODES = tuple(_LOOP_MODE_WORDS)
# tests/js/test_level_note_0275.js tìm đúng dòng dưới và hai chỗ cộng FULL_LEVEL_NOTE.
_LOOP_MODE_MAC_DINH = "full"
# Nhắc hẹn mức suggest không đề xuất gì, chỉ đọc rồi báo.
_REMINDER_MODE_WORDS = dict(_LOOP_MODE_WORDS, suggest="chỉ đọc rồi báo lại")
# Câu dặn model giải thích mức full cho người chưa từng mở form chọn mức.
FULL_LEVEL_NOTE = (
    " Nói rõ với user bằng lời thường: việc này ở mức Được làm hết, tới giờ sẽ tự sửa file, chạy "
    "lệnh và thao tác ra ngoài (gửi tin, đăng bài, tạo đơn) mà không hỏi lại; muốn nhẹ hơn thì "
    "nói để đổi sang mức Viết nháp (auto) hoặc Chỉ gợi ý (suggest)."
)


def _muc_hop_le(value) -> str:
    level = _norm(value)
    return level if level in _LOOP_MODES else _LOOP_MODE_MAC_DINH


# ================================================================================ kho loop (file)
# ---\n<yaml>\n---\n<thân>: phải đọc được giống _FM_RE của self_improve.py (\A, \Z và re.S ở đây
# là đúng nghĩa ^, $ và DOTALL bên đó khi không bật MULTILINE).
_FM_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.S)


def _loops_dir(vault_root: str) -> Path:
    return Path(vault_root, "Naota", "loops")


def _is_loop_id(vault_root: str, rid: str) -> bool:
    """id thuộc kho loop (có file Naota/loops/<id>.md) hay thuộc kho nhắc hẹn."""
    return (_loops_dir(vault_root) / f"{rid}.md").is_file()


def _yaml_scalar(value) -> str:
    """Giá trị YAML luôn đọc lại được cho mọi chuỗi người hay model gõ.

    Ghi chuỗi nháy kép kiểu JSON (YAML 1.2 nhận trọn JSON) thay vì đi thoát từng ký tự đặc biệt.
    Chỉ cần sót một ký tự như '-', '@', '*', '|' ở đầu là frontmatter hỏng, list_loops bỏ qua file
    và loop biến mất khỏi tab Việc trong khi tool vẫn báo tạo xong."""
    return json.dumps(str(value or ""), ensure_ascii=False)


def _read_frontmatter(text: str):
    """(frontmatter dạng dict, thân) hoặc None khi file không mở đầu bằng khung ---."""
    found = _FM_RE.match(text)
    if not found:
        return None
    head, body = found.groups()
    try:
        meta = yaml.safe_load(head)
    except Exception:
        meta = None
    return (meta if isinstance(meta, dict) else {}), body


def _render_loop(meta: list, body: str) -> str:
    """Ghép file loop từ danh sách (khoá, giá trị YAML đã viết sẵn) và thân."""
    head = "\n".join(f"{k}: {v}" for k, v in meta)
    return f"---\n{head}\n---\n\n{body}\n"


def _save(fp: Path, text: str) -> None:
    """Ghi qua file tạm rồi đổi tên, để bộ chạy không bao giờ đọc trúng file ghi dở."""
    partial = fp.parent / (fp.name + ".tmp")
    partial.write_text(text, encoding="utf-8")
    os.replace(partial, fp)


def _inside_loops(vault_root: str, slug: str) -> Path | None:
    """Đường file loop của slug, None khi slug trỏ ra ngoài Naota/loops."""
    folder = _loops_dir(vault_root)
    fp = folder / f"{slug}.md"
    try:
        same_folder = fp.resolve().parent == folder.resolve()
    except Exception:
        same_folder = False
    return fp if same_folder else None


def _create_loop_file(
    vault_root: str,
    name: str,
    prompt: str,
    schedule: str,
    owner_chat: str = "",
    brain_name: str = "",
    mode: str = "",
    bot_id: str = "",
    agent: str = "",
) -> str:
    """Tạo Naota/loops/<slug>.md ở trạng thái tắt, rồi trả câu báo cho model."""
    if not vault_root:
        return _NO_BRAIN
    title = str(name or "").strip() or "Việc mới"
    task = str(prompt or "").strip()
    if not task:
        return (
            "ERROR: thiếu 'prompt' - mỗi vòng loop cần biết làm gì (viết tự-đủ, không phụ thuộc "
            "chat)"
        )
    slug = _slugify_vn(title)
    target = _loops_dir(vault_root) / f"{slug}.md"
    if target.exists():
        return (
            f"ERROR: đã có việc tên '{title}' (Naota/loops/{slug}.md) - sửa nó thay vì tạo bản sao "
            "(vd đổi lịch/nội dung của file đó)"
        )
    mode = _muc_hop_le(mode)
    every = _interval_min(schedule)
    if every is None:
        return (
            f"ERROR: không rõ chu kỳ '{schedule}' - nói rõ số + đơn vị (vd '120m', '2 tiếng', "
            "'mỗi ngày', 'mỗi tuần', 'mỗi tháng'), hoặc nếu là mốc giờ cố định thì dùng cron 5 "
            "trường (vd '0 7 * * *' = 7h sáng mỗi ngày). TUYỆT ĐỐI không tự đoán 5 phút."
        )
    meta = [
        ("type", "loop"),
        ("name", _yaml_scalar(title)),
        ("slug", slug),
        ("enabled", "false"),
        ("mode", mode),
        # Không có goal: custom thì self_improve coi là goal business, chỉ đọc số liệu MCP và bỏ
        # qua thân file: loop chạy nhưng không làm việc người dùng dặn.
        ("goal", "custom"),
        ("interval_min", str(every)),
        ("owner_chat", _yaml_scalar((owner_chat or "").strip())),
    ]
    # Chatbot riêng đặt thì ghi bot_id; đặt trong khung chat cộng sự thì mỗi vòng chạy bằng vai
    # trợ lý đó.
    extra = (("bot_id", bot_id), ("agent", agent))
    meta += [(key, _yaml_scalar(value)) for key, value in extra if value]
    meta.append(("updated", _today()))
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _save(target, _render_loop(meta, task))
    except Exception as e:
        return _failed("ghi file loop lỗi", e)
    o_dau = f" trong brain {brain_name}" if brain_name else ""
    note = FULL_LEVEL_NOTE if mode == "full" else ""
    return (
        f"Đã tạo việc lặp '{title}'{o_dau} (Naota/loops/{slug}.md), chạy mỗi {every} phút, mức "
        f"quyền {mode} ({_LOOP_MODE_WORDS[mode]}). Đang TẮT (enabled: false): người dùng vào tab "
        "Việc trong dashboard bấm Bật thì nó mới chạy."
    ) + _start_note(schedule) + note


def _loop_summary(fp: Path) -> dict | None:
    """Một dòng tóm tắt của file loop, None khi file đọc không được hay không có frontmatter."""
    try:
        parsed = _read_frontmatter(fp.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    if parsed is None:
        return None
    meta = parsed[0]
    return dict(
        id=fp.stem,
        name=str(meta.get("name") or fp.stem),
        enabled=bool(meta.get("enabled", False)),
        mode=str(meta.get("mode", "full") or "full"),
        interval_min=meta.get("interval_min", 0),
        agent=str(meta.get("agent") or "").strip(),
    )


def _list_loops(vault_root: str) -> list:
    """Tóm tắt các loop của brain, tự đọc frontmatter (import self_improve sẽ kéo cả main.py)."""
    folder = _loops_dir(vault_root) if vault_root else None
    if folder is None or not folder.is_dir():
        return []
    summaries = (_loop_summary(fp) for fp in sorted(folder.glob("*.md")))
    return [row for row in summaries if row is not None]


def _cancel_loop_file(vault_root: str, slug: str) -> str:
    """Xoá file loop. Bộ chạy quét thư mục mỗi lượt, file mất là loop thôi chạy."""
    fp = _inside_loops(vault_root, slug)
    if fp is None:
        return "ERROR: id không hợp lệ"
    try:
        fp.unlink()
    except FileNotFoundError:
        return f"ERROR: không thấy việc lặp '{slug}' trong Naota/loops"
    except Exception as e:
        return _failed("xoá file lỗi", e)
    return f"Đã xoá việc lặp '{slug}'."


def _loop_parts(slug: str, text: str):
    """(frontmatter, thân, lỗi) của file loop sắp sửa. Lỗi rỗng nghĩa là đọc được."""
    found = _FM_RE.match(text)
    if not found:
        return None, "", f"ERROR: file loop '{slug}' không có frontmatter hợp lệ"
    try:
        meta = yaml.safe_load(found.group(1)) or {}
    except Exception as e:
        return None, "", f"ERROR: frontmatter lỗi: {e}"
    if isinstance(meta, dict):
        return meta, found.group(2), ""
    return None, "", "ERROR: frontmatter lỗi"


def _update_loop_file(vault_root: str, slug: str, fields: dict) -> str:
    """Viết lại frontmatter của một loop. Chỉ đổi tên, lời dặn, chu kỳ, trợ lý; bật tắt và mức
    quyền đổi ở dashboard, nơi chủ nhìn thấy cả danh sách."""
    fp = _inside_loops(vault_root, slug)
    if fp is None or not fp.is_file():
        return f"ERROR: không thấy việc lặp '{slug}'"
    try:
        current = fp.read_text(encoding="utf-8-sig")  # Notepad may add a BOM
    except Exception as e:
        return _failed("đọc file loop lỗi", e)
    meta, body, problem = _loop_parts(slug, current)
    if problem:
        return problem

    new_schedule = fields.get("schedule")
    if new_schedule:
        every = _interval_min(str(new_schedule))
        reading = _read(str(new_schedule))
        fixed_hour = reading is not None and reading.kind == schedule_words.CRON
        if every is None and (fixed_hour or _is_cron(str(new_schedule))):
            return (
                f"ERROR: việc lặp '{slug}' chỉ chạy theo khoảng cách, không nhận giờ cố định "
                f"'{new_schedule}'. Chưa sửa gì. Muốn chạy theo giờ đó thì gọi op=create việc mới "
                "với cùng lời dặn, tạo xong mới op=cancel việc này."
            )
        if every is None:
            return (
                f"ERROR: không rõ chu kỳ '{new_schedule}' - nói rõ số + đơn vị (vd '120m', "
                "'2 tiếng', 'mỗi ngày')"
            )
        meta["interval_min"] = every
    new_name, new_prompt = fields.get("name"), fields.get("prompt")
    if new_name:
        meta["name"] = str(new_name)
    if new_prompt:
        body = str(new_prompt).strip() + "\n"
    agent = fields.get("agent")
    if agent:
        if agent == _AGENT_CLEAR:
            meta.pop("agent", None)
        else:
            meta["agent"] = str(agent)
    meta["updated"] = _today()

    pairs = [
        (k, _yaml_scalar(v) if isinstance(v, str) else json.dumps(v, default=str))
        for k, v in meta.items()
    ]
    try:
        _save(fp, _render_loop(pairs, body.strip()))
    except Exception as e:
        return _failed("ghi file loop lỗi", e)
    return (
        f"Đã sửa việc lặp '{meta.get('name') or slug}' (mỗi {meta.get('interval_min')} phút). "
        "Trạng thái bật/tắt giữ nguyên."
        + _start_note(str(new_schedule or ""))
        + _agent_note(agent)
    )


# ===================================================================================== trợ lý
# Các cách gọi để trả việc về chính Naota. naota-core cũng tính: việc không trợ lý vốn chạy bằng
# Naota Core.
_AGENT_BACK_TO_NAOTA = frozenset({"naota", "naota-core", "core", "none", "-"})
# Giá trị /reminders/update hiểu là "bỏ trợ lý" (reminders.AGENT_CLEAR).
_AGENT_CLEAR = "-"
# Dạng slug cả hai bộ chạy chấp nhận: mở đầu bằng chữ hay số ascii, sau đó thêm '_', '.', '-',
# dài tối đa 120. Slug khác dạng bị bỏ lúc chạy và việc lặng lẽ về Naota.
_SLUG_HEAD = frozenset(string.ascii_letters + string.digits)
_SLUG_BODY = _SLUG_HEAD | frozenset("_.-")


def _agent_slug_ok(slug: str) -> bool:
    return (
        0 < len(slug) <= 120
        and slug[0] in _SLUG_HEAD
        and set(slug) <= _SLUG_BODY
        and ".." not in slug
    )


def _agents_dir(vault_root: str) -> Path:
    """agents/ phẳng ở gốc brain; brain cũ chỉ có Naota/agents thì dùng chỗ đó."""
    flat = Path(vault_root) / "agents"
    legacy = Path(vault_root) / "Naota" / "agents"
    if not flat.is_dir() and legacy.is_dir():
        return legacy
    return flat


def _agent_display_name(fp: Path) -> str:
    """Tên trong frontmatter của file trợ lý; không có thì dùng slug."""
    try:
        parsed = _read_frontmatter(fp.read_text(encoding="utf-8"))
    except Exception:
        parsed = None
    meta = parsed[0] if parsed else {}
    return str(meta.get("name") or "").strip() or fp.stem


def _list_agents(vault_root: str) -> list:
    """[(slug, tên hiển thị)] các trợ lý của brain, không tính Naota Core."""
    folder = _agents_dir(vault_root)
    if not folder.is_dir():
        return []
    files = [fp for fp in sorted(folder.glob("*.md")) if fp.stem != "naota-core"]
    return [(fp.stem, _agent_display_name(fp)) for fp in files if _agent_slug_ok(fp.stem)]


def _resolve_agent(vault_root: str, value: str) -> tuple:
    """(slug, lỗi) cho tham số agent của op=update; slug _AGENT_CLEAR là trả về Naota.

    Nhận slug chính xác, chữ trả về Naota, slug không phân biệt hoa thường, hoặc tên hiển thị khi
    chỉ một trợ lý mang tên đó. Nhiều trợ lý trùng tên thì báo lỗi kèm các slug để model hỏi lại."""
    wanted = str(value or "").strip()
    roster = _list_agents(vault_root)
    slugs = [slug for slug, _shown in roster]
    if wanted in slugs:
        return wanted, ""
    if wanted.lower() in _AGENT_BACK_TO_NAOTA:
        return _AGENT_CLEAR, ""
    key = _strip_diacritics(wanted)
    by_slug = [slug for slug in slugs if slug.lower() == key]
    by_name = sorted(slug for slug, shown in roster if _strip_diacritics(shown) == key)
    for hits in (by_slug, by_name):
        if len(hits) == 1:
            return hits[0], ""
    if by_name:
        return "", (
            f"ERROR: {len(by_name)} assistants are named '{wanted}': {', '.join(by_name)}. "
            "Ask the owner which one and pass its slug. Nothing was changed."
        )
    known = ", ".join(f"{slug} ({shown})" for slug, shown in roster) or "none"
    return "", (
        f"ERROR: no assistant '{wanted}' in this brain. Assistants: {known}. Pass 'naota' to give "
        "the job back to Naota. Nothing was changed."
    )


# Nhắc trơn và việc script không gọi model: với chúng trợ lý chỉ là chỗ xếp việc trên trang
# Nhiệm vụ.
_NO_MODEL_MODES = frozenset({"notify", "script"})


def _agent_note(agent, mode: str = "") -> str:
    """Câu chốt khi một lần sửa đổi người chạy việc."""
    if agent == _AGENT_CLEAR:
        return " From the next run the job runs as Naota itself, under no assistant."
    if not agent:
        return ""
    if mode in _NO_MODEL_MODES:
        return (
            f" The job is now filed under assistant '{agent}' on the Tasks page. It runs no model, "
            "so nothing else changes; results go to the same recipient as before."
        )
    return (
        f" From the next run the job runs as assistant '{agent}' (its prompt, memory and rules); "
        "results go to the same recipient as before."
    )


# ======================================================================== kho nhắc hẹn (HTTP)
# BẮT BUỘC async. Handler plugin chạy ngay trên event loop của uvicorn (plugins_host gọi handler
# rồi await, không đẩy sang thread). Một lời gọi đồng bộ vào chính server này sẽ chặn đúng event
# loop phải trả lời nó: treo cả server tới hết giờ chờ. test_naota_schedule.py canh điều này.
async def _store_call(method: str, path: str, **request):
    """(json server trả, None) khi gọi được kho nhắc hẹn; (None, lỗi) khi không."""
    try:
        async with httpx.AsyncClient(timeout=_HTTP_WAIT_S) as client:
            reply = await client.request(method, _local_url(path), **request)
        return reply.json(), None
    except Exception as e:
        return None, e


def _next_runs_line(runs) -> str:
    """Đọc lại ba lần chạy sắp tới bằng ngày tháng, để chủ xác nhận mà không phải hiểu cron."""
    days = [str(r["human"]) for r in (runs or []) if isinstance(r, dict) and r.get("human")]
    if days:
        return " Ba lần chạy tới: " + "; ".join(days) + ". Đọc lại các ngày này cho user xác nhận."
    return ""


# Câu thêm sau khi tạo, theo từng cờ server xác nhận đã nhận.
_REMINDER_EXTRAS = (
    ("remember_last", " Mỗi lần chạy sẽ nhận lại kết quả lần trước."),
    ("speak", " Kết quả sẽ kèm tin thoại đọc thành tiếng."),
    (
        "call",
        " Tới giờ Naota sẽ GỌI ĐẾN trên trang Naota đang mở: bấm Nghe là vào cuộc gọi và Naota "
        "đọc kết quả; không mở Naota thì kết quả vẫn tới như tin nhắn thường.",
    ),
)


def _created_reminder_text(data: dict, brain_name: str) -> str:
    o_dau = f" (brain {brain_name})" if brain_name else ""
    rid, due = data.get("id"), data.get("due_human") or "?"
    cron = data.get("cron")
    if not cron:
        parts = [f"Đã đặt nhắc hẹn lúc {due}{o_dau} (id {rid})."]
    else:
        loi_lich = data.get("cron_human") or cron
        parts = [
            f"Đã đặt lịch lặp {loi_lich} (cron {cron}){o_dau} (id {rid}), lần chạy kế tiếp "
            f"{due}." + _next_runs_line(data.get("next_runs"))
        ]
    mq = _norm(data.get("muc_quyen"))
    if mq and data.get("mode") == "task":
        parts.append(f" Mức quyền {mq} ({_REMINDER_MODE_WORDS.get(mq, mq)}).")
        parts.append(FULL_LEVEL_NOTE if mq == "full" else "")
    parts += [note for flag, note in _REMINDER_EXTRAS if data.get(flag)]
    return "".join(parts)


async def _post_reminder(payload: dict, brain_name: str = "") -> str:
    """POST /reminders trên localhost (miễn đăng nhập, cùng đường curl của engine)."""
    data, problem = await _store_call("POST", "/reminders", json=payload)
    if problem is not None:
        return _failed("gọi kho nhắc hẹn lỗi", problem)
    if data.get("ok"):
        return _created_reminder_text(data, brain_name)
    if not data.get("can_force"):
        return f"ERROR: {data.get('error') or 'tạo nhắc hẹn thất bại'}"
    # Thiếu điều kiện (thường là chưa nối kênh báo), không phải sai cú pháp. Chủ quyết, model không
    # được tự vượt: từng có cron "báo qua Telegram" dựng lúc Telegram chưa nối rồi im.
    return (
        f"ERROR: {data.get('error')}\n"
        "→ BÁO LẠI CHO USER đúng thứ còn thiếu ở trên và HỎI: đấu Telegram trước, hay vẫn tạo "
        "dù chưa ai nhận được báo? User đồng ý tạo tiếp thì gọi lại tool với "
        "allow_no_channel=true. KHÔNG tự quyết hộ."
    )


async def _get_reminders(vault_root: str) -> dict:
    empty = {"pending": [], "history": []}
    data, problem = await _store_call("GET", "/reminders", params={"brain": vault_root})
    if problem is not None:
        return {**empty, "error": f"{type(problem).__name__}: {problem}"}
    return data if isinstance(data, dict) else empty


async def _cancel_reminder(vault_root: str, rid: str) -> str:
    form = {"id": rid, "brain": vault_root}
    data, problem = await _store_call("POST", "/reminders/cancel", data=form)
    if problem is not None:
        return _failed("huỷ nhắc hẹn lỗi", problem)
    if data.get("ok"):
        return f"Đã huỷ nhắc hẹn {rid}."
    why = data.get("error") or "không rõ lý do (có thể id sai/đã xong)"
    return f"ERROR: không huỷ được ({why})."


async def _update_reminder(vault_root: str, rid: str, fields: dict) -> str:
    form = {"id": rid, "brain": vault_root, **fields}
    data, problem = await _store_call("POST", "/reminders/update", data=form)
    if problem is not None:
        return _failed("sửa lịch lỗi", problem)
    if not data.get("ok"):
        return f"ERROR: {data.get('error') or 'không sửa được'}"
    saved = data.get("reminder") or {}
    lich = saved.get("cron_human") or saved.get("cron")
    sang = f" thành '{lich}'" if lich else ""
    return (
        f"Đã sửa lịch {rid}{sang}, lần chạy kế tiếp {saved.get('due_human') or '?'}."
        + _next_runs_line(saved.get("next_runs"))
        + _agent_note(fields.get("agent"), str(saved.get("mode") or ""))
    )


# ================================================================== lượt chat đang gọi tool
def _current_turn() -> dict:
    try:
        from turn_context import current

        return current() or {}
    except Exception:
        return {}


def _turn_bot() -> str:
    """Chatbot riêng đang trả lời lượt này (host gắn, model không đặt được); lượt của chủ là rỗng."""
    return str(_current_turn().get("bot_id") or "").strip()


def _guess_running_chat(vault_root: str) -> str:
    """Khung chat duy nhất đang chạy của brain theo sổ lượt, rỗng khi không chắc."""
    try:
        from luot_dang_chay import doan_chat_id

        return doan_chat_id(vault_root) or ""
    except Exception:
        return ""


def _turn_origin(vault_root: str) -> tuple:
    """(người nhận, trợ lý) của lượt đang tạo việc, lấy từ host chứ không từ model.

    Lượt trên dashboard cho người nhận 'web:<id phiên>', để kết quả quay về đúng khung chat đã hỏi
    (khung chat cộng sự không có khối kênh nào dạy model id này). Lượt Kanban, chatbot, Telegram thì
    để trống, giữ thứ model truyền. Trợ lý là slug cộng sự gắn với khung chat đó: việc sẽ chạy bằng
    vai trợ lý ấy và nằm dưới trợ lý ấy ở trang Nhiệm vụ.

    Engine chưa mang được ngữ cảnh lượt thì hỏi sổ lượt đang chạy: chỉ nhận khi brain có đúng một
    khung chat đang chạy và không vướng việc nền (cùng luật với naota_task)."""
    turn = _current_turn()
    if not turn:
        return _guess_running_chat(vault_root), ""
    session = str(turn.get("session_id") or "").strip()
    on_web = turn.get("kenh") == "dashboard" and session
    return ("web:" + session if on_web else ""), str(turn.get("assistant") or "").strip()


def _origin_note(result: str, auto_chat: str, assistant: str) -> str:
    """Câu thêm sau khi tạo: ai nhận kết quả (khi tool tự gắn) và trợ lý nào chạy. Lỗi thì thôi."""
    if str(result or "").startswith("ERROR"):
        return ""
    recipient = f" Kết quả báo về khung chat đang hỏi ({auto_chat})." if auto_chat else ""
    runner = (
        f" Tới giờ việc chạy bằng vai trợ lý '{assistant}' (prompt, bộ nhớ và luật của trợ lý đó)."
        if assistant
        else ""
    )
    return recipient + runner


# =========================================================================================== op
def _s(args: dict, key: str) -> str:
    return str(args.get(key) or "").strip()


def _chat_arg(args: dict) -> str:
    return _s(args, "chat_id") or _s(args, "owner_chat")


def _job_id(args: dict, missing: str) -> tuple:
    """(id, lỗi) cho các op làm trên một việc đã có; lỗi là câu `missing` khi thiếu id."""
    rid = _s(args, "id")
    return rid, ("" if rid else missing)


def _bool_or_none(value):
    """Chỉ nhận bool thật; thiếu hay sai kiểu thì None (không đổi gì)."""
    return value if isinstance(value, bool) else None


def _flag_text(value: bool) -> str:
    return "true" if value else "false"


async def _create_script_job(vault_root, args, name, script, schedule) -> str:
    """Việc chạy một file trong Naota/scripts theo lịch, không gọi model. Server tự kiểm tên file
    lúc tạo (chỉ một tên file, không kèm đường dẫn)."""
    timing, err = _script_time_payload(schedule)
    if timing is None:
        return err
    given_chat = _chat_arg(args)
    turn_chat, assistant = _turn_origin(vault_root)
    payload = {
        "text": _s(args, "prompt"),
        "label": name,
        "mode": "script",
        "script": script,
        "brain": vault_root,
        "chat_id": given_chat or turn_chat,
        "created_by": "naota_schedule",
        **timing,
    }
    # The Tasks page files the job under the chatbot or assistant whose chat made it.
    owners = {"bot_id": _turn_bot(), "agent": assistant}
    payload.update((key, value) for key, value in owners.items() if value)
    brain = Path(vault_root).name
    reply = await _post_reminder(payload, brain_name=brain)
    if not str(reply or "").startswith("ERROR"):
        reply += _origin_note(reply, "" if given_chat else turn_chat, "")
        reply += _agent_note(assistant, "script") + _start_note(schedule)
    return reply


def _reminder_payload(vault_root, args, name, prompt, schedule, chat_id, notify_only, bot, assistant):
    """Thân POST /reminders cho nhắc hẹn hoặc việc tới giờ.

    notify_only chỉ dán lời nhắc vào chat (mode notify), không dựng engine và MCP như mode task;
    trước đây mode bị gắn cứng là task nên lời nhắc nào cũng tốn một lượt model."""
    payload = {
        "text": prompt,
        "label": name,
        "mode": "notify" if notify_only else "task",
        "brain": vault_root,
        "chat_id": chat_id,
        "created_by": "naota_schedule",
        "allow_no_channel": bool(args.get("allow_no_channel")),
    }
    # Trường chỉ gửi khi có giá trị. muc_quyen bỏ trống thì server tự đặt mặc định; nhắc trơn
    # không chạy model nên không có kết quả lần trước để nhớ.
    optional = {
        "muc_quyen": _norm(args.get("muc_quyen")),
        "remember_last": bool(args.get("remember_last")) and not notify_only,
        "speak": bool(args.get("speak")),
        "call": bool(args.get("call")),
        "bot_id": bot,
        "agent": assistant,
    }
    payload.update((key, value) for key, value in optional.items() if value)
    payload.update(_reminder_time_payload(schedule))
    return payload


async def _do_create(vault_root: str, args: dict) -> str:
    name, prompt, schedule, script = (_s(args, k) for k in ("name", "prompt", "schedule", "script"))
    if script and name and schedule:
        problem = _schedule_problem(schedule)
        if problem:
            return problem
        return await _create_script_job(vault_root, args, name, script, schedule)
    if script:
        return (
            "ERROR: a script job needs 'name', 'script' (a file name in Naota/scripts) and "
            "'schedule'."
        )
    if not (name and prompt and schedule):
        return "ERROR: cần đủ 'name', 'prompt' và 'schedule' để tạo việc."
    problem = _schedule_problem(schedule)
    if problem:
        return problem

    notify_only = bool(args.get("notify_only"))
    given_chat = _chat_arg(args)
    turn_chat, assistant = _turn_origin(vault_root)
    chat_id = given_chat or turn_chat
    brain_name = Path(vault_root).name
    bot = _turn_bot()
    if _route_kind(schedule, notify_only) == "loop":
        reply = _create_loop_file(
            vault_root,
            name=name,
            prompt=prompt,
            schedule=schedule,
            owner_chat=chat_id,
            brain_name=brain_name,
            mode=_s(args, "muc_quyen"),
            bot_id=bot,
            agent=assistant,
        )
    else:
        body = _reminder_payload(
            vault_root, args, name, prompt, schedule, chat_id, notify_only, bot, assistant
        )
        reply = await _post_reminder(body, brain_name=brain_name)
    return reply + _origin_note(reply, "" if given_chat else turn_chat, assistant)


# Tên trường của /reminders/update khi khác tên tham số của tool.
_REMINDER_FIELD = {"name": "label", "prompt": "text"}


async def _do_update(vault_root: str, args: dict) -> str:
    rid, err = _job_id(args, "ERROR: cần 'id' để sửa (lấy từ op=list).")
    if err:
        return err

    # Phần đổi được ở cả loop lẫn nhắc hẹn.
    common = {key: _s(args, key) for key in ("name", "prompt", "schedule") if _s(args, key)}
    problem = _schedule_problem(common.get("schedule", ""))
    if problem:
        return problem
    wanted_agent = _s(args, "agent")
    if wanted_agent:
        # Đối chiếu với file trợ lý trước: gõ sai tên mà vẫn lưu thì việc lặng lẽ chạy bằng Naota.
        slug, err = _resolve_agent(vault_root, wanted_agent)
        if err:
            return err
        common["agent"] = slug

    # Phần chỉ kho nhắc hẹn nhận. Trước đây update im lặng bỏ qua chúng mà vẫn đáp "Đã sửa", nên
    # model báo đã đổi mức trong khi chưa đổi gì.
    level = _norm(args.get("muc_quyen"))
    if level and level not in _LOOP_MODES:
        return (
            f"ERROR: invalid muc_quyen '{level}' (use suggest, auto or full). Nothing was changed."
        )
    remember = _bool_or_none(args.get("remember_last"))
    asked = {
        "muc_quyen": level or None,
        "chat_id": _s(args, "chat_id") or None,
        "speak": _bool_or_none(args.get("speak")),
        "call": _bool_or_none(args.get("call")),
    }
    only_reminder = {key: value for key, value in asked.items() if value is not None}
    if not common and not only_reminder and remember is None:
        return (
            "ERROR: nothing to change - pass at least one of name / prompt / schedule / agent / "
            "remember_last / muc_quyen / chat_id / speak / call."
        )

    if _is_loop_id(vault_root, rid):
        refused = list(only_reminder) + (["remember_last"] if remember is not None else [])
        if refused:
            return (
                "ERROR: a loop takes only name / prompt / schedule / agent here; "
                + ", ".join(refused)
                + " of a loop is changed on the Tasks page. Nothing was changed."
            )
        return _update_loop_file(vault_root, rid, common)

    # Kho nhắc hẹn: đổi sang tên trường của /reminders/update, cờ bool gửi dạng chữ.
    form = {_REMINDER_FIELD.get(k, k): v for k, v in common.items() if k != "schedule"}
    if "schedule" in common:
        form.update(_reminder_time_payload(common["schedule"]))
    for key, value in only_reminder.items():
        form[key] = _flag_text(value) if isinstance(value, bool) else value
    if remember is not None:
        form["remember_last"] = _flag_text(remember)
    return await _update_reminder(vault_root, rid, form)


def _loop_row(lp: dict) -> str:
    runner = f", assistant {lp['agent']}" if lp.get("agent") else ", runs as Naota"
    state = "bật" if lp["enabled"] else "tắt"
    return (
        f"- [{lp['id']}] {lp['name']} - mỗi {lp['interval_min']} phút, đang {state}, mode "
        f"{lp['mode']}{runner}"
    )


def _reminder_row(r: dict) -> str:
    # Lịch kể bằng lời ("7:00 mỗi ngày") kèm biểu thức gốc, để model kể lại chủ hiểu ngay.
    bits = []
    if r.get("cron"):
        bits.append(f" (lặp {r.get('cron_human') or r.get('cron')} - cron {r.get('cron')})")
    script = r.get("script") if r.get("mode") == "script" else ""
    if script:
        bits.append(f" (script {script})")
    bits.append(f", assistant {r.get('agent')}" if r.get("agent") else ", runs as Naota")
    if r.get("status") == "paused":
        bits.append(", ĐANG TẠM NGHỈ (tới giờ không chạy cho tới khi bật lại ở trang Nhiệm vụ)")
    skipped = int(r.get("missed_total") or 0)
    if skipped:
        # Lần bị bỏ vì lần trước tới trễ hay chạy quá lâu.
        bits.append(f" - {skipped} runs skipped because an earlier run was late")
    head = f"- [{r.get('id')}] {r.get('label') or r.get('text')} - kế tiếp {r.get('due_human')}"
    return head + "".join(bits)


async def _do_list(vault_root: str) -> str:
    # Luôn đọc đủ hai kho: bỏ một kho là model báo "không có việc nào" trong khi việc vẫn ở kho kia.
    lines = [_loop_row(lp) for lp in _list_loops(vault_root)]
    if lines:
        lines.insert(0, "Việc LẶP (Naota/loops):")
    store = await _get_reminders(vault_root)
    live = [*(store.get("pending") or []), *(store.get("paused") or [])]
    pending = [_reminder_row(r) for r in live]
    if pending:
        lines += ["Nhắc hẹn / lịch (kho reminders):", *pending]
    if store.get("error"):
        lines.append(f"(không đọc được kho nhắc hẹn: {store['error']})")
    if lines:
        return "\n".join(lines)
    return "Chưa có việc định kỳ hay nhắc hẹn nào (cả kho loop lẫn kho reminders đều trống)."


async def _do_cancel(vault_root: str, args: dict) -> str:
    rid, err = _job_id(args, "ERROR: cần 'id' để huỷ (lấy từ kết quả op=list).")
    if err:
        return err
    if not _is_loop_id(vault_root, rid):
        return await _cancel_reminder(vault_root, rid)
    return _cancel_loop_file(vault_root, rid)


async def naota_schedule(args: dict, cctx) -> str:
    """Điểm vào của tool: kiểm brain rồi chuyển sang đúng việc theo op (thiếu op là create)."""
    args = args or {}
    brain = getattr(cctx, "vault_root", None)
    if not brain:
        return _NO_BRAIN
    # Tra tên hàm lúc gọi (không giữ sẵn tham chiếu) để test thay được từng hàm.
    jobs = {
        "create": lambda: _do_create(brain, args),
        "list": lambda: _do_list(brain),
        "update": lambda: _do_update(brain, args),
        "cancel": lambda: _do_cancel(brain, args),
    }
    op = _norm(args.get("op") or "create")
    job = jobs.get(op)
    if job is None:
        return f"ERROR: op không hợp lệ: {op!r} (dùng {'|'.join(jobs)})"
    return await job()

# ==================================================================== mô tả cho model, schema
_DESCRIPTION = (
    "Đặt, xem, sửa hoặc huỷ việc chạy ĐỊNH KỲ hay NHẮC HẸN ngay trong chat, không phải tự viết YAML "
    "vào Naota/loops hay tự curl POST /reminders. GỌI khi user nói kiểu: 'tạo cho tôi việc "
    "mỗi 2 tiếng quét đơn' (op=create, schedule='120m' hoặc 'mỗi 2 tiếng'), '7h sáng nào "
    "cũng nhắc tôi doanh thu' (schedule='0 7 * * *'), '30 phút nữa nhắc tôi gọi khách' "
    "(schedule='30 phút nữa'), 'còn việc gì đang chạy không' (op=list), hoặc 'đổi giờ việc "
    "đó sang 8h' (op=update, id lấy từ op=list, schedule='0 8 * * *'), hoặc 'huỷ việc quét "
    "đơn đi' (op=cancel, id lấy từ op=list trước). To hand existing jobs to another "
    "assistant ('let the sales assistant run these jobs'): op=update with id and agent, "
    "one call per job. ĐỦ ĐIỀU KIỆN MỚI TẠO: trước khi op=create, tự hỏi việc này tới giờ "
    "chạy có ĐỦ thứ cần không (nguồn dữ liệu đã đấu chưa, kênh báo kết quả đã có chưa). "
    "Thiếu thì NÓI THẲNG thiếu gì và hỏi user, KHÔNG tạo trước rồi im lặng để nó chạy thất "
    "bại mỗi ngày. CHỈ GỌI khi user ra lệnh rõ ràng với lịch tự động của Naota; KHÔNG gọi "
    "chỉ vì câu có 'đặt lịch', booking, tư vấn 1-1, cuộc hẹn, hoặc đang bàn về sản "
    "phẩm/UX/marketing. Trong các trường hợp đó phải trả lời hội thoại bình thường, không "
    "op=list/create/cancel. Tool TỰ CHỌN kho: lịch LẶP+BỀN ('120m'/'2h'/'mỗi X tiếng'/'90 "
    "phút') ghi file Naota/loops/<slug>.md (sửa được trong Obsidian, mặc định TẮT + "
    "chỉ-gợi-ý, phải vào tab Việc bật tay); lịch giờ cố định lặp lại (cron 5 trường '0 7 * "
    "* *', macro '@daily') hoặc một lần ('30 phút nữa', '8h30', '2026-07-20 09:00') vào "
    "kho nhắc hẹn có sẵn."
)

# test_scheduled_call_0203.py đọc nguyên dòng "call" của schema bên dưới.
_CALL_DOC = (
    "true = tới giờ Naota GỌI ĐẾN như cuộc gọi trên trang Naota đang mở, user bấm "
    'Nghe thì Naota đọc kết quả và nói chuyện tiếp ("7h gọi đọc báo cáo cho anh").'
)


def _schema() -> dict:
    def text(doc):
        return {"type": "string", "description": doc}

    def switch(doc):
        return {"type": "boolean", "description": doc}

    props = {
        "op": {
            "type": "string",
            "enum": ["create", "list", "update", "cancel"],
            "description": (
                "create = tạo việc mới (cần name/prompt/schedule); list = liệt kê MỌI việc đang "
                "có, cả loop lẫn nhắc hẹn; update = sửa việc đã có theo id (truyền "
                "name/prompt/schedule/agent - trường nào không truyền thì giữ nguyên); cancel = "
                "huỷ 1 việc theo id (lấy từ op=list)."
            ),
        },
        "name": text("Tên ngắn của việc, vd 'Quét đơn mỗi 2 tiếng' (op=create)."),
        "prompt": text(
            "Nội dung cần làm mỗi lần chạy/nhắc (op=create) - viết TỰ ĐỦ, không phụ thuộc "
            "ngữ cảnh chat hiện tại vì sẽ chạy lúc không ai hỏi."
        ),
        "schedule": text(
            "Lịch (op=create). Lặp+bền: '120m' (mỗi 120 phút), '2h', 'mỗi 2 tiếng', '90 "
            "phút'. Cố định lặp lại: cron 5 trường '0 7 * * *', macro '@daily'. Một lần: '30 "
            "phút nữa', '8h30' (qua giờ hôm nay -> tự sang mai), hoặc đủ ngày giờ "
            "'2026-07-20 09:00'."
        ),
        "script": text(
            "op=create: a script FILE NAME in Naota/scripts (e.g. 'check_shop.py'; "
            ".py/.sh/.ps1/.js/.bat). With it the job runs that script on schedule and no "
            "model at all (cheap, fits a check every minute); 'prompt' is optional; an "
            "interval like '1m' is fine, no 5-minute floor. It can read customer chats and bot "
            "logs: GET $NAOTA_INBOX_URL?op=chats|messages&id=|bots|bot_log&bot= with "
            "'Authorization: Bearer $NAOTA_INBOX_KEY'; brain=<folder> or * needs the owner's tick."
        ),
        "notify_only": switch(
            "true = CHỈ nhắc bằng lời, MỘT LẦN (kho reminders, dù schedule trông giống chu "
            "kỳ lặp): tới giờ dán nguyên văn prompt vào chat người đặt, KHÔNG chạy model hay "
            "tool nào (không gửi Zalo, không đọc MCP). Việc cần LÀM gì đó lúc tới giờ thì để "
            "false. Mặc định false."
        ),
        "muc_quyen": {
            "type": "string",
            "enum": list(_LOOP_MODES),
            "description": (
                "Quyền của việc lúc chạy, áp cho cả loop lẫn nhắc hẹn. 'full' (mặc định) = dùng "
                "được mọi công cụ đã đấu, gồm cả hành động ra ngoài (gửi tin, đăng bài, tạo đơn, "
                "thanh toán). 'auto' = đọc + ghi file, không hành động ra ngoài. 'suggest' = chỉ "
                "đọc rồi báo lại. Chỉ hạ mức khi user muốn vậy."
            ),
        },
        "speak": switch("true = tới giờ gửi kèm TIN THOẠI đọc kết quả thành tiếng (user muốn nghe)."),
        "call": {"type": "boolean", "description": _CALL_DOC},
        "remember_last": switch(
            "true = mỗi lần chạy nhận lại kết quả lần trước (theo dõi, báo cái mới). Chỉ cho "
            "nhắc hẹn tự làm, không cho loop."
        ),
        "chat_id": text(
            "Người nhận kết quả: `web:<id phiên>` (dashboard) hoặc chat_id Telegram. Bỏ "
            "trống thì tool tự gắn khung chat đang hỏi."
        ),
        "allow_no_channel": switch(
            "Chỉ đặt true khi tool đã báo THIẾU KÊNH GỬI, bạn đã nói với user thiếu gì, và "
            "user vẫn muốn tạo. TUYỆT ĐỐI không tự đặt true ngay lần gọi đầu."
        ),
        "agent": text(
            "op=update: hand the job to another assistant from the Partners page, by slug "
            "(agents/<slug>.md) or by its name when only one assistant has it; 'naota' gives "
            "it back to Naota. From the next run the job runs as that assistant (its prompt, "
            "memory and rules) and the Tasks page files it under it. op=list shows who runs "
            "each job. One call per job id."
        ),
        "id": text("id việc cần sửa/huỷ (op=update|cancel) - lấy từ kết quả op=list."),
    }
    return {"type": "object", "properties": props, "required": ["op"]}


def register(ctx) -> None:
    ctx.register_tool(
        name="naota_schedule",
        description=_DESCRIPTION,
        handler=naota_schedule,
        min_mode="safe",
        schema=_schema(),
    )
