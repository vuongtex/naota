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
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import httpx
import yaml


# ===================================================================================== giờ, đường
def _tz():
    """Múi giờ cấu hình của server; chạy lẻ ngoài server thì coi là giờ Việt Nam (UTC+7)."""
    try:
        import localefmt

        return localefmt.tz()
    except Exception:
        return timezone(timedelta(hours=7))


def _today() -> str:
    return datetime.now(_tz()).date().isoformat()


def _local_url(path: str) -> str:
    raw = os.getenv("NAOTA_PORT", "7777")
    port = int(raw) if str(raw).strip().isdigit() else 7777
    return f"http://127.0.0.1:{port}{path}"


# Mọi lời gọi về server chờ tối đa chừng này giây.
_HTTP_WAIT_S = 10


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

_RE_SO_VA_DON_VI = re.compile(rf"({_SO})\s*({_DON_VI})")       # "2 tieng", "120m", "moi 90 phut"
_RE_CHI_SO_DON_VI = re.compile(rf"{_SO}(?:{_DON_VI})")         # cả chuỗi chỉ là "120m"
_RE_DON_VI_TRON = re.compile(rf"\b({_DON_VI})\b")              # "moi ngay": một đơn vị
_RE_TU_GIO_NAY = re.compile(rf"({_SO})({_DON_VI})(?:nua|toi|sau)?")  # "30phutnua"
_RE_GIO_DONG_HO = re.compile(r"\b(\d{1,2})[h:](\d{2})?\b")      # "7h", "7h30", "07:00"
_RE_TRUONG_CRON = re.compile(r"[\dA-Za-z*/,\-]+")
_RE_MOI = re.compile(r"\bmoi\b")
_RE_NGAY = re.compile(r"\bngay\b")
_RE_BUOI = re.compile(r"\b(?:sang|trua|chieu|toi)\b")
_RE_BUOI_CHIEU_TOI = re.compile(r"\b(?:chieu|toi)\b")


def _so(raw: str) -> float:
    return float(raw.replace(",", "."))


def _is_cron(schedule: str) -> bool:
    """Macro bắt đầu bằng '@' hoặc đúng 5 trường cron (cron_util.py hiểu cả hai)."""
    text = (schedule or "").strip()
    if text.startswith("@"):
        return True
    fields = text.split()
    return len(fields) == 5 and all(_RE_TRUONG_CRON.fullmatch(f) for f in fields)


def _daily_cron(schedule: str) -> Optional[str]:
    """'M H * * *' cho lịch một giờ cố định mỗi ngày, None nếu không phải kiểu đó.

    Cần cả hai: ý "mỗi ngày" (chữ "mỗi" kèm một buổi hay chữ "ngày", hoặc cụm "hằng ngày") và một
    giờ đồng hồ. "mỗi 7 tiếng" hay "mỗi 7h" thiếu ý mỗi ngày nên vẫn là khoảng cách; "mỗi sáng"
    thiếu giờ nên chưa thành cron. Không đoán."""
    t = _strip_diacritics(schedule or "")
    moi_ngay = (_RE_MOI.search(t) and (_RE_BUOI.search(t) or _RE_NGAY.search(t))) or "hang ngay" in t
    gio = _RE_GIO_DONG_HO.search(t) if moi_ngay else None
    if gio is None:
        return None
    h, m = int(gio.group(1)), int(gio.group(2) or 0)
    if h < 12 and _RE_BUOI_CHIEU_TOI.search(t):
        h += 12  # "7h tối" là 19 giờ
    return f"{m} {h} * * *" if h <= 23 and m <= 59 else None


def _so_phut_chu_ky(schedule: str) -> Optional[float]:
    """Số phút thô của một chu kỳ đọc từ chuỗi lịch, None khi không thấy số hay đơn vị nào."""
    t = _strip_diacritics(schedule or "")
    found = _RE_SO_VA_DON_VI.search(t)
    if found:
        return _so(found.group(1)) * _PHUT_MOI_DON_VI[found.group(2)]
    bare = _RE_DON_VI_TRON.search(t)
    return float(_PHUT_MOI_DON_VI[bare.group(1)]) if bare else None


def _route_kind(schedule: str, notify_only: bool = False) -> str:
    """'loop' (lặp theo khoảng cách, thành file) hay 'reminder' (kho nhắc hẹn).

    Chỉ nhắc (notify_only) thì luôn là reminder, kể cả khi chuỗi trông như chu kỳ."""
    text = (schedule or "").strip()
    if notify_only or _is_cron(text) or _daily_cron(text):
        return "reminder"
    t = _strip_diacritics(text)
    lap = _RE_MOI.search(t) or _RE_CHI_SO_DON_VI.fullmatch(t.replace(" ", ""))
    return "loop" if lap else "reminder"


def _interval_min(schedule: str) -> Optional[int]:
    """Số phút giữa hai vòng của một loop, sàn 5 phút như bộ chạy (self_improve).

    '120m' và '2 tiếng' là 120, 'mỗi ngày' là 1440, 'mỗi tuần' 10080, 'mỗi tháng' 43200. Đọc không
    ra thì None, và nơi gọi PHẢI báo lỗi cho model hỏi lại: tự lấy một con số mặc định là có thể
    chạy mỗi 5 phút, tốn tiền và bắn tin Telegram thật liên tục."""
    minutes = _so_phut_chu_ky(schedule)
    return None if minutes is None else max(5, int(round(minutes)))


def _reminder_time_payload(schedule: str) -> dict:
    """Trường thời gian gửi kèm POST /reminders.

    Cron (hay giờ cố định mỗi ngày đổi ra cron) thì {'cron'}; "<số><đơn vị> [nữa|tới|sau]" thì
    {'delay_min'}; còn lại gửi nguyên chuỗi ở {'at'} cho reminders.resolve_due tự đọc ("8h30",
    "2026-07-20 09:00"...)."""
    text = (schedule or "").strip()
    cron = text if _is_cron(text) else _daily_cron(text)
    if cron:
        return {"cron": cron}
    rel = _RE_TU_GIO_NAY.fullmatch(_strip_diacritics(text).replace(" ", ""))
    if rel:
        return {"delay_min": _so(rel.group(1)) * _PHUT_MOI_DON_VI[rel.group(2)]}
    return {"at": text}


def _script_time_payload(schedule: str):
    """(trường thời gian, lỗi) cho việc chạy script.

    Lịch khoảng cách thì lặp bằng repeat_min, sàn chỉ 1 phút vì script không gọi model nên canh
    dày vẫn rẻ; lần đầu chạy sau đúng một chu kỳ. Lịch khác đi như nhắc hẹn thường."""
    if _route_kind(schedule) != "loop":
        return _reminder_time_payload(schedule), ""
    minutes = _so_phut_chu_ky(schedule) or 0
    if minutes <= 0:
        return None, (
            f"ERROR: cannot read the interval '{schedule}' for a script job. Examples: '1m', "
            "'5 minutes', '2h'."
        )
    every = max(1, int(round(minutes)))
    return {"repeat_min": every, "delay_min": every}, ""


# ========================================================================== mức quyền, lời chốt
_LOOP_MODES = ("suggest", "auto", "full")
# tests/js/test_level_note_0275.js tìm đúng dòng dưới và hai chỗ cộng FULL_LEVEL_NOTE.
_LOOP_MODE_MAC_DINH = "full"
_LOOP_MODE_WORDS = {
    "full": "toàn quyền, tự thao tác ra ngoài",
    "auto": "chỉ ghi file nháp",
    "suggest": "chỉ đọc rồi đề xuất",
}
_REMINDER_MODE_WORDS = {**_LOOP_MODE_WORDS, "suggest": "chỉ đọc rồi báo lại"}
# Câu dặn model giải thích mức full cho người chưa từng mở form chọn mức.
FULL_LEVEL_NOTE = (
    " Nói rõ với user bằng lời thường: việc này ở mức Toàn quyền, tới giờ sẽ tự sửa file, chạy "
    "lệnh và thao tác ra ngoài (gửi tin, đăng bài, tạo đơn) mà không hỏi lại; muốn nhẹ hơn thì "
    "nói để đổi sang mức chỉ ghi nháp (auto) hoặc chỉ đọc (suggest)."
)


def _muc_hop_le(value) -> str:
    level = str(value or "").strip().lower()
    return level if level in _LOOP_MODES else _LOOP_MODE_MAC_DINH


# ================================================================================ kho loop (file)
# ---\n<yaml>\n---\n<thân>: phải đọc được giống _FM_RE của self_improve.py.
_FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.DOTALL)


def _loops_dir(vault_root: str) -> Path:
    return Path(vault_root) / "Naota" / "loops"


def _yaml_scalar(value) -> str:
    """Giá trị YAML luôn đọc lại được cho mọi chuỗi người hay model gõ.

    Ghi chuỗi nháy kép kiểu JSON (YAML 1.2 nhận trọn JSON) thay vì đi thoát từng ký tự đặc biệt.
    Chỉ cần sót một ký tự như '-', '@', '*', '|' ở đầu là frontmatter hỏng, list_loops bỏ qua file
    và loop biến mất khỏi tab Việc trong khi tool vẫn báo tạo xong."""
    return json.dumps(str(value or ""), ensure_ascii=False)


def _read_frontmatter(text: str):
    """(frontmatter dạng dict, thân) hoặc None khi file không mở đầu bằng khung ---."""
    m = _FM_RE.match(text)
    if m is None:
        return None
    try:
        meta = yaml.safe_load(m.group(1))
    except Exception:
        meta = None
    return (meta if isinstance(meta, dict) else {}), m.group(2)


def _render_loop(meta: list, body: str) -> str:
    """Ghép file loop từ danh sách (khoá, giá trị YAML đã viết sẵn) và thân."""
    head = "\n".join(f"{k}: {v}" for k, v in meta)
    return f"---\n{head}\n---\n\n{body}\n"


def _save(fp: Path, text: str) -> None:
    """Ghi qua file tạm rồi đổi tên, để bộ chạy không bao giờ đọc trúng file ghi dở."""
    tmp = fp.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(fp)


def _inside_loops(vault_root: str, slug: str) -> Optional[Path]:
    """Đường file loop của slug, None khi slug trỏ ra ngoài Naota/loops."""
    folder = _loops_dir(vault_root)
    fp = folder / f"{slug}.md"
    try:
        return fp if fp.resolve().parent == folder.resolve() else None
    except Exception:
        return None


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
        return "ERROR: không xác định được brain đang làm việc"
    name = (name or "").strip() or "Việc mới"
    prompt = (prompt or "").strip()
    if not prompt:
        return (
            "ERROR: thiếu 'prompt' - mỗi vòng loop cần biết làm gì (viết tự-đủ, không phụ thuộc "
            "chat)"
        )
    slug = _slugify_vn(name)
    fp = _loops_dir(vault_root) / f"{slug}.md"
    if fp.exists():
        return (
            f"ERROR: đã có việc tên '{name}' (Naota/loops/{slug}.md) - sửa nó thay vì tạo bản sao "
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
        ("name", _yaml_scalar(name)),
        ("slug", slug),
        ("enabled", "false"),
        ("mode", mode),
        # Không có goal: custom thì self_improve coi là goal business, chỉ đọc số liệu MCP và bỏ
        # qua thân file: loop chạy nhưng không làm việc người dùng dặn.
        ("goal", "custom"),
        ("interval_min", str(every)),
        ("owner_chat", _yaml_scalar((owner_chat or "").strip())),
    ]
    if bot_id:
        meta.append(("bot_id", _yaml_scalar(bot_id)))
    if agent:
        # Đặt trong khung chat cộng sự: mỗi vòng chạy bằng vai trợ lý đó.
        meta.append(("agent", _yaml_scalar(agent)))
    meta.append(("updated", _today()))
    try:
        fp.parent.mkdir(parents=True, exist_ok=True)
        _save(fp, _render_loop(meta, prompt))
    except Exception as e:
        return f"ERROR: ghi file loop lỗi: {type(e).__name__}: {e}"
    o_dau = f" trong brain {brain_name}" if brain_name else ""
    note = FULL_LEVEL_NOTE if mode == "full" else ""
    return (
        f"Đã tạo việc lặp '{name}'{o_dau} (Naota/loops/{slug}.md), chạy mỗi {every} phút, mức "
        f"quyền {mode} ({_LOOP_MODE_WORDS[mode]}). Đang TẮT (enabled: false): người dùng vào tab "
        "Việc trong dashboard bấm Bật thì nó mới chạy."
    ) + note


def _list_loops(vault_root: str) -> list:
    """Tóm tắt các loop của brain, tự đọc frontmatter (import self_improve sẽ kéo cả main.py)."""
    folder = _loops_dir(vault_root) if vault_root else None
    if folder is None or not folder.is_dir():
        return []
    rows = []
    for fp in sorted(folder.glob("*.md")):
        try:
            parsed = _read_frontmatter(fp.read_text(encoding="utf-8"))
        except Exception:
            parsed = None
        if parsed is None:
            continue
        meta = parsed[0]
        rows.append({
            "id": fp.stem,
            "name": str(meta.get("name") or fp.stem),
            "enabled": bool(meta.get("enabled", False)),
            "mode": str(meta.get("mode", "full") or "full"),
            "interval_min": meta.get("interval_min", 0),
            "agent": str(meta.get("agent") or "").strip(),
        })
    return rows


def _cancel_loop_file(vault_root: str, slug: str) -> str:
    fp = _inside_loops(vault_root, slug)
    if fp is None:
        return "ERROR: id không hợp lệ"
    if not fp.is_file():
        return f"ERROR: không thấy việc lặp '{slug}' trong Naota/loops"
    try:
        fp.unlink()
    except Exception as e:
        return f"ERROR: xoá file lỗi: {type(e).__name__}: {e}"
    return f"Đã xoá việc lặp '{slug}'."


def _update_loop_file(vault_root: str, slug: str, fields: dict) -> str:
    """Viết lại frontmatter của một loop. Chỉ đổi tên, lời dặn, chu kỳ, trợ lý; bật tắt và mức
    quyền đổi ở dashboard, nơi chủ nhìn thấy cả danh sách."""
    fp = _inside_loops(vault_root, slug)
    try:
        if fp is None or not fp.is_file():
            return f"ERROR: không thấy việc lặp '{slug}'"
        text = fp.read_text(encoding="utf-8")
    except Exception as e:
        return f"ERROR: đọc file loop lỗi: {type(e).__name__}: {e}"
    m = _FM_RE.match(text)
    if m is None:
        return f"ERROR: file loop '{slug}' không có frontmatter hợp lệ"
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except Exception as e:
        return f"ERROR: frontmatter lỗi: {e}"
    if not isinstance(meta, dict):
        return "ERROR: frontmatter lỗi"
    body = m.group(2)

    if fields.get("schedule"):
        every = _interval_min(str(fields["schedule"]))
        if every is None:
            return (
                f"ERROR: không rõ chu kỳ '{fields['schedule']}' - nói rõ số + đơn vị (vd '120m', "
                "'2 tiếng', 'mỗi ngày')"
            )
        meta["interval_min"] = every
    if fields.get("name"):
        meta["name"] = str(fields["name"])
    if fields.get("prompt"):
        body = str(fields["prompt"]).strip() + "\n"
    agent = fields.get("agent")
    if agent == _AGENT_CLEAR:
        meta.pop("agent", None)
    elif agent:
        meta["agent"] = str(agent)
    meta["updated"] = _today()

    pairs = [
        (k, _yaml_scalar(v) if isinstance(v, str) else json.dumps(v, default=str))
        for k, v in meta.items()
    ]
    try:
        _save(fp, _render_loop(pairs, body.strip()))
    except Exception as e:
        return f"ERROR: ghi file loop lỗi: {type(e).__name__}: {e}"
    return (
        f"Đã sửa việc lặp '{meta.get('name') or slug}' (mỗi {meta.get('interval_min')} phút). "
        "Trạng thái bật/tắt giữ nguyên." + _agent_note(agent)
    )


# ===================================================================================== trợ lý
# Các cách gọi để trả việc về chính Naota. naota-core cũng tính: việc không trợ lý vốn chạy bằng
# Naota Core.
_AGENT_BACK_TO_NAOTA = frozenset({"naota", "naota-core", "core", "none", "-"})
# Giá trị /reminders/update hiểu là "bỏ trợ lý" (reminders.AGENT_CLEAR).
_AGENT_CLEAR = "-"
# Dạng slug cả hai bộ chạy chấp nhận; slug khác dạng bị bỏ lúc chạy và việc lặng lẽ về Naota.
_AGENT_SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")


def _agents_dir(vault_root: str) -> Path:
    """agents/ phẳng ở gốc brain; brain cũ chỉ có Naota/agents thì dùng chỗ đó."""
    root = Path(vault_root)
    for folder in (root / "agents", root / "Naota" / "agents"):
        if folder.is_dir():
            return folder
    return root / "agents"


def _list_agents(vault_root: str) -> list:
    """[(slug, tên hiển thị)] các trợ lý của brain, không tính Naota Core."""
    folder = _agents_dir(vault_root)
    if not folder.is_dir():
        return []
    out = []
    for fp in sorted(folder.glob("*.md")):
        slug = fp.stem
        if slug == "naota-core" or ".." in slug or not _AGENT_SLUG_RE.fullmatch(slug):
            continue
        try:
            parsed = _read_frontmatter(fp.read_text(encoding="utf-8"))
        except Exception:
            parsed = None
        shown = str((parsed[0] if parsed else {}).get("name") or "").strip()
        out.append((slug, shown or slug))
    return out


def _resolve_agent(vault_root: str, value: str) -> tuple:
    """(slug, lỗi) cho tham số agent của op=update; slug _AGENT_CLEAR là trả về Naota.

    Nhận slug chính xác, chữ trả về Naota, slug không phân biệt hoa thường, hoặc tên hiển thị khi
    chỉ một trợ lý mang tên đó. Nhiều trợ lý trùng tên thì báo lỗi kèm các slug để model hỏi lại."""
    wanted = str(value or "").strip()
    agents = _list_agents(vault_root)
    if wanted in {slug for slug, _ in agents}:
        return wanted, ""
    if wanted.lower() in _AGENT_BACK_TO_NAOTA:
        return _AGENT_CLEAR, ""
    key = _strip_diacritics(wanted)
    by_slug = [slug for slug, _ in agents if slug.lower() == key]
    if len(by_slug) == 1:
        return by_slug[0], ""
    by_name = sorted(slug for slug, shown in agents if _strip_diacritics(shown) == key)
    if len(by_name) == 1:
        return by_name[0], ""
    if by_name:
        return "", (
            f"ERROR: {len(by_name)} assistants are named '{wanted}': {', '.join(by_name)}. "
            "Ask the owner which one and pass its slug. Nothing was changed."
        )
    known = ", ".join(f"{slug} ({shown})" for slug, shown in agents) or "none"
    return "", (
        f"ERROR: no assistant '{wanted}' in this brain. Assistants: {known}. Pass 'naota' to give "
        "the job back to Naota. Nothing was changed."
    )


def _agent_note(agent, mode: str = "") -> str:
    """Câu chốt khi một lần sửa đổi người chạy việc. Nhắc trơn và việc script không gọi model, nên
    với chúng trợ lý chỉ là chỗ xếp việc trên trang Nhiệm vụ."""
    if not agent:
        return ""
    if agent == _AGENT_CLEAR:
        return " From the next run the job runs as Naota itself, under no assistant."
    if mode in ("notify", "script"):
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
async def _local_json(method: str, path: str, **request):
    async with httpx.AsyncClient(timeout=_HTTP_WAIT_S) as client:
        reply = await client.request(method, _local_url(path), **request)
    return reply.json()


def _next_runs_line(runs) -> str:
    """Đọc lại ba lần chạy sắp tới bằng ngày tháng, để chủ xác nhận mà không phải hiểu cron."""
    days = [str(r["human"]) for r in (runs or []) if isinstance(r, dict) and r.get("human")]
    if not days:
        return ""
    return " Ba lần chạy tới: " + "; ".join(days) + ". Đọc lại các ngày này cho user xác nhận."


def _created_reminder_text(data: dict, brain_name: str) -> str:
    o_dau = f" (brain {brain_name})" if brain_name else ""
    rid, due = data.get("id"), data.get("due_human") or "?"
    if data.get("cron"):
        loi_lich = data.get("cron_human") or data["cron"]
        parts = [
            f"Đã đặt lịch lặp {loi_lich} (cron {data['cron']}){o_dau} (id {rid}), lần chạy kế "
            f"tiếp {due}." + _next_runs_line(data.get("next_runs"))
        ]
    else:
        parts = [f"Đã đặt nhắc hẹn lúc {due}{o_dau} (id {rid})."]
    mq = str(data.get("muc_quyen") or "").strip().lower()
    if mq and data.get("mode") == "task":
        parts.append(f" Mức quyền {mq} ({_REMINDER_MODE_WORDS.get(mq, mq)}).")
        parts.append(FULL_LEVEL_NOTE if mq == "full" else "")
    if data.get("remember_last"):
        parts.append(" Mỗi lần chạy sẽ nhận lại kết quả lần trước.")
    if data.get("speak"):
        parts.append(" Kết quả sẽ kèm tin thoại đọc thành tiếng.")
    if data.get("call"):
        parts.append(
            " Tới giờ Naota sẽ GỌI ĐẾN trên trang Naota đang mở: bấm Nghe là vào cuộc gọi và Naota "
            "đọc kết quả; không mở Naota thì kết quả vẫn tới như tin nhắn thường."
        )
    return "".join(parts)


async def _post_reminder(payload: dict, brain_name: str = "") -> str:
    """POST /reminders trên localhost (miễn đăng nhập, cùng đường curl của engine)."""
    try:
        data = await _local_json("POST", "/reminders", json=payload)
    except Exception as e:
        return f"ERROR: gọi kho nhắc hẹn lỗi: {type(e).__name__}: {e}"
    if data.get("ok"):
        return _created_reminder_text(data, brain_name)
    if data.get("can_force"):
        # Thiếu điều kiện (thường là chưa nối kênh báo), không phải sai cú pháp. Chủ quyết, model
        # không được tự vượt: từng có cron "báo qua Telegram" dựng lúc Telegram chưa nối rồi im.
        return (
            f"ERROR: {data.get('error')}\n"
            "→ BÁO LẠI CHO USER đúng thứ còn thiếu ở trên và HỎI: đấu Telegram trước, hay vẫn tạo "
            "dù chưa ai nhận được báo? User đồng ý tạo tiếp thì gọi lại tool với "
            "allow_no_channel=true. KHÔNG tự quyết hộ."
        )
    return f"ERROR: {data.get('error') or 'tạo nhắc hẹn thất bại'}"


async def _get_reminders(vault_root: str) -> dict:
    try:
        data = await _local_json("GET", "/reminders", params={"brain": vault_root})
    except Exception as e:
        return {"pending": [], "history": [], "error": f"{type(e).__name__}: {e}"}
    return data if isinstance(data, dict) else {"pending": [], "history": []}


async def _cancel_reminder(vault_root: str, rid: str) -> str:
    try:
        data = await _local_json("POST", "/reminders/cancel", data={"id": rid, "brain": vault_root})
    except Exception as e:
        return f"ERROR: huỷ nhắc hẹn lỗi: {type(e).__name__}: {e}"
    if data.get("ok"):
        return f"Đã huỷ nhắc hẹn {rid}."
    return f"ERROR: không huỷ được ({data.get('error') or 'không rõ lý do (có thể id sai/đã xong)'})."


async def _update_reminder(vault_root: str, rid: str, fields: dict) -> str:
    try:
        data = await _local_json(
            "POST", "/reminders/update", data={"id": rid, "brain": vault_root, **fields}
        )
    except Exception as e:
        return f"ERROR: sửa lịch lỗi: {type(e).__name__}: {e}"
    if not data.get("ok"):
        return f"ERROR: {data.get('error') or 'không sửa được'}"
    rem = data.get("reminder") or {}
    when = rem.get("cron_human") or rem.get("cron") or ""
    sang = f" thành '{when}'" if when else ""
    return (
        f"Đã sửa lịch {rid}{sang}, lần chạy kế tiếp {rem.get('due_human') or '?'}."
        + _next_runs_line(rem.get("next_runs"))
        + _agent_note(fields.get("agent"), str(rem.get("mode") or ""))
    )


# ================================================================== lượt chat đang gọi tool
def _current_turn() -> dict:
    try:
        import turn_context

        return turn_context.current() or {}
    except Exception:
        return {}


def _turn_bot() -> str:
    """Chatbot riêng đang trả lời lượt này (host gắn, model không đặt được); lượt của chủ là rỗng."""
    return str(_current_turn().get("bot_id") or "").strip()


def _turn_origin(vault_root: str) -> tuple:
    """(người nhận, trợ lý) của lượt đang tạo việc, lấy từ host chứ không từ model.

    Lượt trên dashboard cho người nhận 'web:<id phiên>', để kết quả quay về đúng khung chat đã hỏi
    (khung chat cộng sự không có khối kênh nào dạy model id này). Lượt Kanban, chatbot, Telegram thì
    để trống, giữ thứ model truyền. Trợ lý là slug cộng sự gắn với khung chat đó: việc sẽ chạy bằng
    vai trợ lý ấy và nằm dưới trợ lý ấy ở trang Nhiệm vụ.

    Engine chưa mang được ngữ cảnh lượt thì hỏi sổ lượt đang chạy: chỉ nhận khi brain có đúng một
    khung chat đang chạy và không vướng việc nền (cùng luật với naota_task)."""
    turn = _current_turn()
    if turn:
        session = str(turn.get("session_id") or "").strip()
        on_web = turn.get("kenh") == "dashboard" and session
        return ("web:" + session if on_web else ""), str(turn.get("assistant") or "").strip()
    try:
        import luot_dang_chay

        return luot_dang_chay.doan_chat_id(vault_root) or "", ""
    except Exception:
        return "", ""


def _origin_note(result: str, auto_chat: str, assistant: str) -> str:
    """Câu thêm sau khi tạo: ai nhận kết quả (khi tool tự gắn) và trợ lý nào chạy. Lỗi thì thôi."""
    if str(result or "").startswith("ERROR"):
        return ""
    out = ""
    if auto_chat:
        out += f" Kết quả báo về khung chat đang hỏi ({auto_chat})."
    if assistant:
        out += (
            f" Tới giờ việc chạy bằng vai trợ lý '{assistant}' (prompt, bộ nhớ và luật của trợ lý "
            "đó)."
        )
    return out


# =========================================================================================== op
def _s(args: dict, key: str) -> str:
    return str(args.get(key) or "").strip()


def _chat_arg(args: dict) -> str:
    return _s(args, "chat_id") or _s(args, "owner_chat")


def _bool_or_none(value):
    """Chỉ nhận bool thật; thiếu hay sai kiểu thì None (không đổi gì)."""
    return value if isinstance(value, bool) else None


def _flag_text(value: bool) -> str:
    return "true" if value else "false"


async def _create_script_job(vault_root, args, name, script, schedule) -> str:
    """Việc chạy một file trong Naota/scripts theo lịch, không gọi model. Server tự kiểm tên file
    lúc tạo (chỉ một tên file, không kèm đường dẫn)."""
    timing, err = _script_time_payload(schedule)
    if err:
        return err
    payload = {
        "text": _s(args, "prompt"),
        "label": name,
        "mode": "script",
        "script": script,
        "brain": vault_root,
        "chat_id": _chat_arg(args),
        "created_by": "naota_schedule",
        **timing,
    }
    return await _post_reminder(payload, brain_name=Path(vault_root).name)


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
        "allow_no_channel": bool(args.get("allow_no_channel") or False),
    }
    level = _s(args, "muc_quyen").lower()
    if level:  # bỏ trống thì server tự đặt mặc định
        payload["muc_quyen"] = level
    if args.get("remember_last") and not notify_only:
        payload["remember_last"] = True
    payload.update({flag: True for flag in ("speak", "call") if args.get(flag)})
    if bot:
        payload["bot_id"] = bot
    if assistant:
        payload["agent"] = assistant
    payload.update(_reminder_time_payload(schedule))
    return payload


async def _do_create(vault_root: str, args: dict) -> str:
    name, prompt, schedule = _s(args, "name"), _s(args, "prompt"), _s(args, "schedule")
    script = _s(args, "script")
    if script:
        if not (name and schedule):
            return (
                "ERROR: a script job needs 'name', 'script' (a file name in Naota/scripts) and "
                "'schedule'."
            )
        return await _create_script_job(vault_root, args, name, script, schedule)
    if not (name and prompt and schedule):
        return "ERROR: cần đủ 'name', 'prompt' và 'schedule' để tạo việc."

    notify_only = bool(args.get("notify_only") or False)
    given_chat = _chat_arg(args)
    origin_chat, assistant = _turn_origin(vault_root)
    chat_id = given_chat or origin_chat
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
    return reply + _origin_note(reply, "" if given_chat else origin_chat, assistant)


async def _do_update(vault_root: str, args: dict) -> str:
    rid = _s(args, "id")
    if not rid:
        return "ERROR: cần 'id' để sửa (lấy từ op=list)."

    # Phần đổi được ở cả loop lẫn nhắc hẹn.
    common = {key: _s(args, key) for key in ("name", "prompt", "schedule") if _s(args, key)}
    if _s(args, "agent"):
        # Đối chiếu với file trợ lý trước: gõ sai tên mà vẫn lưu thì việc lặng lẽ chạy bằng Naota.
        slug, err = _resolve_agent(vault_root, _s(args, "agent"))
        if err:
            return err
        common["agent"] = slug

    # Phần chỉ kho nhắc hẹn nhận. Trước đây update im lặng bỏ qua chúng mà vẫn đáp "Đã sửa", nên
    # model báo đã đổi mức trong khi chưa đổi gì.
    level = _s(args, "muc_quyen").lower()
    if level and level not in _LOOP_MODES:
        return (
            f"ERROR: invalid muc_quyen '{level}' (use suggest, auto or full). Nothing was changed."
        )
    remember = _bool_or_none(args.get("remember_last"))
    speak, call = _bool_or_none(args.get("speak")), _bool_or_none(args.get("call"))
    chat = _s(args, "chat_id")
    only_reminder = [
        key
        for key, value in (("muc_quyen", level), ("chat_id", chat), ("speak", speak), ("call", call))
        if value not in (None, "")
    ]
    if not common and not only_reminder and remember is None:
        return (
            "ERROR: nothing to change - pass at least one of name / prompt / schedule / agent / "
            "remember_last / muc_quyen / chat_id / speak / call."
        )

    if (_loops_dir(vault_root) / f"{rid}.md").is_file():
        refused = only_reminder + (["remember_last"] if remember is not None else [])
        if refused:
            return (
                "ERROR: a loop takes only name / prompt / schedule / agent here; "
                + ", ".join(refused)
                + " of a loop is changed on the Tasks page. Nothing was changed."
            )
        return _update_loop_file(vault_root, rid, common)

    # Kho nhắc hẹn: đổi tên khoá sang tên trường của /reminders/update.
    form = {}
    if "name" in common:
        form["label"] = common["name"]
    if "prompt" in common:
        form["text"] = common["prompt"]
    if "schedule" in common:
        form.update(_reminder_time_payload(common["schedule"]))
    for key, value in (("remember_last", remember), ("call", call)):
        if value is not None:
            form[key] = _flag_text(value)
    if level:
        form["muc_quyen"] = level
    if chat:
        form["chat_id"] = chat
    if speak is not None:
        form["speak"] = _flag_text(speak)
    if "agent" in common:
        form["agent"] = common["agent"]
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
    if r.get("mode") == "script" and r.get("script"):
        bits.append(f" (script {r.get('script')})")
    bits.append(f", assistant {r.get('agent')}" if r.get("agent") else ", runs as Naota")
    skipped = int(r.get("missed_total") or 0)
    if skipped:
        # Lần bị bỏ vì lần trước tới trễ hay chạy quá lâu.
        bits.append(f" - {skipped} runs skipped because an earlier run was late")
    head = f"- [{r.get('id')}] {r.get('label') or r.get('text')} - kế tiếp {r.get('due_human')}"
    return head + "".join(bits)


async def _do_list(vault_root: str) -> str:
    out = []
    loops = _list_loops(vault_root)
    if loops:
        out += ["Việc LẶP (Naota/loops):"] + [_loop_row(lp) for lp in loops]
    store = await _get_reminders(vault_root)
    pending = store.get("pending") or []
    if pending:
        out += ["Nhắc hẹn / lịch (kho reminders):"] + [_reminder_row(r) for r in pending]
    if store.get("error"):
        out.append(f"(không đọc được kho nhắc hẹn: {store['error']})")
    return "\n".join(out) or (
        "Chưa có việc định kỳ hay nhắc hẹn nào (cả kho loop lẫn kho reminders đều trống)."
    )


async def _do_cancel(vault_root: str, args: dict) -> str:
    rid = _s(args, "id")
    if not rid:
        return "ERROR: cần 'id' để huỷ (lấy từ kết quả op=list)."
    if (_loops_dir(vault_root) / f"{rid}.md").is_file():
        return _cancel_loop_file(vault_root, rid)
    return await _cancel_reminder(vault_root, rid)


async def naota_schedule(args: dict, cctx) -> str:
    """Điểm vào của tool: kiểm brain rồi chuyển sang đúng việc theo op (thiếu op là create)."""
    args = args or {}
    brain = getattr(cctx, "vault_root", None)
    if not brain:
        # Không bao giờ đoán brain: rơi về Brain Default là ghi nhầm brain mà không ai hay.
        return "ERROR: không xác định được brain đang làm việc"
    # Tra tên hàm lúc gọi (không giữ sẵn tham chiếu) để test thay được từng hàm.
    jobs = {
        "create": lambda: _do_create(brain, args),
        "list": lambda: _do_list(brain),
        "update": lambda: _do_update(brain, args),
        "cancel": lambda: _do_cancel(brain, args),
    }
    op = str(args.get("op") or "create").strip().lower()
    job = jobs.get(op)
    if job is None:
        return f"ERROR: op không hợp lệ: {op!r} (dùng create|list|update|cancel)"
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
            "interval like '1m' is fine, no 5-minute floor."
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
