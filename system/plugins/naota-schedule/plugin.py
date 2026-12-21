"""Plugin có sẵn của Naota: tool naota_schedule, tạo, xem, sửa và huỷ việc định kỳ hay nhắc hẹn từ chat.

Vì sao có tool này
------------------
Hồi chưa có nó, muốn đặt việc định kỳ thì bộ não phải tự viết YAML frontmatter vào
Naota/loops/<slug>.md, hoặc gõ lệnh curl POST /reminders (reminders.py:17 tả đúng đường đó). Tool
này gom hai kho về một chỗ và tự chọn kho theo kiểu lịch:

    - Lịch LẶP theo khoảng cách ("120m", "mỗi 2 tiếng", "2h", "90 phút"): ghi thẳng file
      <vault_root>/Naota/loops/<slug>.md. Một loop vốn chỉ là một file .md (self_improve.py), bộ
      lập lịch nền tự quét thư mục nên không cần gọi API. Không dùng POST /loops: đường đó đòi
      đăng nhập, mà plugin chạy ngay trong tiến trình, kể cả localhost không có phiên, nên gọi
      không lọt (main.py không đưa /loops vào _AUTH_LOCAL_EXACT).
    - Lịch theo GIỜ CỐ ĐỊNH (cron 5 trường "0 7 * * *", macro "@daily"...) hoặc chạy MỘT LẦN
      ("30 phút nữa", "8h30", đủ ngày giờ): gọi HTTP POST /reminders trên 127.0.0.1. Đường này
      được CỐ Ý miễn đăng nhập cho localhost (main.py:70 _AUTH_LOCAL_EXACT).

Những luật an toàn không tham số nào đổi được
---------------------------------------------
    - Loop tạo từ chat LUÔN có enabled: false (người dùng tự bật ở trang Việc), mức quyền mặc định
      là full (luật cũ "không tự giao tiền, đơn, đăng bài, nhắn khách" đã bỏ). Muốn nhẹ hơn thì
      truyền muc_quyen=auto hoặc suggest; mức này áp cho cả loop lẫn nhắc hẹn.
    - ctx.vault_root rỗng thì báo lỗi rõ ràng, TUYỆT ĐỐI không lặng lẽ dùng Brain Default (đúng
      lỗi Task 1 vừa vá ở image_gen và _plugins_server, đừng để nó quay lại).
    - Trùng slug với một việc lặp đã có thì báo lỗi, KHÔNG ghi đè. self_improve.py nhận diện loop
      theo TÊN FILE, nên đẻ thêm một bản ascii cạnh bản gốc là thành hai loop cùng chạy.
    - op=list PHẢI xem CẢ HAI kho (loops và reminders). Sót một kho là model báo "không có việc
      nào" trong khi việc vẫn nằm ở kho kia.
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


def _tz():
    """Múi giờ lấy từ cấu hình. Plugin chạy ngoài tiến trình server thì dùng UTC+7."""
    try:
        import localefmt

        return localefmt.tz()
    except Exception:
        return timezone(timedelta(hours=7))


# Khung frontmatter của file loop: ---\n<yaml>\n---\n<thân>. Phải khớp _FM_RE của self_improve.py.
_FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.DOTALL)

# Đơn vị thời gian đã bỏ dấu, kèm số phút của một đơn vị.
_UNIT_MINUTES = {
    "phut": 1,
    "minute": 1,
    "min": 1,
    "p": 1,
    "m": 1,
    "tieng": 60,
    "hour": 60,
    "gio": 60,
    "h": 60,
    "ngay": 1440,
    "tuan": 10080,
    "thang": 43200,
}
# Thứ tự trong nhóm chọn của regex quan trọng: Python thử từng nhánh theo thứ tự viết, không chọn
# nhánh dài nhất. Nên chữ dài hơn phải đứng trước chữ ngắn là phần đầu của nó ("phut" trước "p",
# "hour" trước "h", "minute" và "min" trước "m"). "ngay", "tuan", "thang" không là phần đầu của
# chữ nào khác nên đặt đâu cũng được.
_UNIT_ORDER = (
    "phut",
    "tieng",
    "gio",
    "hour",
    "ngay",
    "tuan",
    "thang",
    "minute",
    "min",
    "p",
    "h",
    "m",
)
_UNIT_ALT = "|".join(_UNIT_ORDER)
_NUMBER = r"\d+(?:[.,]\d+)?"

# Đơn vị đứng một mình, không có số ("mỗi ngày", "mỗi tuần"): hiểu là một đơn vị.
_BARE_UNIT_RE = re.compile(rf"\b({_UNIT_ALT})\b")
_CRON_TOKEN_RE = re.compile(r"^[\dA-Za-z*/,\-]+$")
# Cả chuỗi chỉ là "<số><đơn vị>", không cách, không chữ thừa: "120m", "2h", "90phut".
_INTERVAL_FULL_RE = re.compile(rf"^{_NUMBER}(?:{_UNIT_ALT})$")
# Số và đơn vị nằm ở đâu cũng được, có thể có "mỗi" phía trước, có thể cách nhau.
_INTERVAL_SEARCH_RE = re.compile(rf"({_NUMBER})\s*({_UNIT_ALT})")
# Mốc tính từ bây giờ: "<số><đơn vị>" với đuôi "nữa", "tới", "sau" có hay không đều được.
_RELATIVE_DELAY_RE = re.compile(rf"^({_NUMBER})({_UNIT_ALT})(?:nua|toi|sau)?$")
# Giờ trên đồng hồ: "7h", "7h30", "07:00". Dùng để nhận ra "mỗi sáng 7h" (một giờ cố định mỗi
# ngày, thành cron), khác hẳn "mỗi 7 tiếng" (cứ cách 7 tiếng một lần).
_CLOCK_RE = re.compile(r"\b(\d{1,2})[h:](\d{2})?\b")
_DAYPART_WORDS = ("sang", "trua", "chieu", "toi")
_MOI_RE = re.compile(r"\bmoi\b")
_NGAY_RE = re.compile(r"\bngay\b")
_AFTERNOON_RE = re.compile(r"\b(chieu|toi)\b")

_LOCAL_TIMEOUT = 10


def _port() -> int:
    try:
        return int(os.getenv("NAOTA_PORT", "7777"))
    except (TypeError, ValueError):
        return 7777


def _local_url(path: str) -> str:
    return f"http://127.0.0.1:{_port()}{path}"


def _today() -> str:
    return datetime.now(_tz()).strftime("%Y-%m-%d")


def _strip_diacritics(s: str) -> str:
    """Bỏ dấu tiếng Việt và viết thường, giống cách _ascii_slug của self_improve.py làm."""
    lowered = (s or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _slugify_vn(name: str) -> str:
    """Tên tiếng Việt bất kỳ thành slug ascii dùng làm tên file. Không còn gì thì là 'viec'."""
    dashed = re.sub(r"[^a-z0-9]+", "-", _strip_diacritics(name))
    return dashed.strip("-") or "viec"


def _is_cron(schedule: str) -> bool:
    """Cron 5 trường (phút giờ ngày tháng thứ) hoặc macro như '@daily' (cron_util.py)."""
    text = (schedule or "").strip()
    if not text:
        return False
    if text.startswith("@"):
        return True
    fields = text.split()
    return len(fields) == 5 and all(_CRON_TOKEN_RE.match(f) for f in fields)


def _number(raw: str) -> float:
    return float(raw.replace(",", "."))


def _daily_cron(schedule: str) -> Optional[str]:
    """Lịch một giờ cố định mỗi ngày ('mỗi sáng 7h', 'mỗi ngày lúc 8h', '7h sáng hằng ngày') thành
    cron 'M H * * *'. Không phải kiểu đó thì trả None, ví dụ 'mỗi 7 tiếng' hay 'mỗi 2 tiếng' là
    lặp theo khoảng cách, không có giờ trong ngày.

    Phải có ĐỦ hai dấu hiệu: (a) ý lặp mỗi ngày, tức chữ "mỗi" đi với một buổi (sáng, trưa, chiều,
    tối) hoặc với chữ "ngày", hoặc cụm "hằng ngày"; và (b) một giờ trên đồng hồ (7h, 7h30, 07:00).
    Thiếu một trong hai thì trả None để nơi gọi đi tiếp nhánh khoảng cách hay mốc tương đối. Không
    đoán mò."""
    norm = _strip_diacritics(schedule or "")
    if not (_MOI_RE.search(norm) or "hang ngay" in norm):
        return None
    has_daypart = any(re.search(rf"\b{word}\b", norm) for word in _DAYPART_WORDS)
    if not (has_daypart or _NGAY_RE.search(norm)):
        # "mỗi 7h", "mỗi 2 tiếng": không có dấu hiệu mỗi ngày, cứ để là khoảng cách.
        return None
    clock = _CLOCK_RE.search(norm)
    if clock is None:
        # Có ý mỗi ngày mà chưa nói giờ ("mỗi sáng"): chưa đủ để thành cron.
        return None
    hour = int(clock.group(1))
    minute = int(clock.group(2) or 0)
    if hour < 12 and _AFTERNOON_RE.search(norm):
        hour += 12  # "7h tối", "7h chiều" nói theo kiểu 12 giờ, đổi sang 24 giờ
    if hour > 23 or minute > 59:
        return None
    return f"{minute} {hour} * * *"


def _route_kind(schedule: str, notify_only: bool = False) -> str:
    """Xếp một chuỗi lịch vào 'loop' (lặp theo khoảng cách, ghi file) hay 'reminder' (kho nhắc hẹn).

    notify_only=True luôn đi kho nhắc hẹn: người dùng chỉ muốn được nhắc, dù chuỗi trông như chu kỳ."""
    if notify_only:
        return "reminder"
    text = (schedule or "").strip()
    # Cron, hay một giờ cố định mỗi ngày ("mỗi sáng 7h"), đã có kho nhắc hẹn lo.
    if _is_cron(text) or _daily_cron(text):
        return "reminder"
    norm = _strip_diacritics(text)
    # Chữ "mỗi" ("mỗi 2 tiếng") tự nó đã là lặp. Chuỗi chỉ gồm số và đơn vị ("120m") cũng vậy.
    if _MOI_RE.search(norm) or _INTERVAL_FULL_RE.fullmatch(norm.replace(" ", "")):
        return "loop"
    # Còn lại là một mốc chạy một lần: "30 phút nữa", "8h30", ngày giờ ISO...
    return "reminder"


def _interval_min(schedule: str) -> Optional[int]:
    """Số phút của một chu kỳ: '120m' là 120, '2 tiếng' hay '2h' là 120, 'mỗi ngày' là 1440, 'mỗi
    tuần' là 10080, 'mỗi tháng' là 43200 (đơn vị không kèm số thì hiểu là một). Ít nhất 5 phút,
    đúng mức sàn cứng của self_improve.py:257.

    Không đọc ra được số hay đơn vị nào rõ ràng (lịch mơ hồ như 'mỗi sáng' không kèm giờ) thì trả
    None. Nơi gọi BẮT BUỘC coi None là lỗi và hỏi lại model, TUYỆT ĐỐI không tự lấy một số phút mặc
    định: chạy nhầm mỗi 5 phút là đốt tiền và gửi tin Telegram thật liên tục."""
    norm = _strip_diacritics(schedule)
    found = _INTERVAL_SEARCH_RE.search(norm)
    if found is not None:
        try:
            amount = _number(found.group(1))
        except ValueError:
            return None
        return max(5, int(round(amount * _UNIT_MINUTES.get(found.group(2), 1))))
    bare = _BARE_UNIT_RE.search(norm)
    if bare is not None:
        return max(5, _UNIT_MINUTES.get(bare.group(1), 1))
    return None


def _yaml_scalar(s: str) -> str:
    """Biến mọi chuỗi do người hay model nhập (tên việc, owner_chat...) thành một giá trị YAML luôn
    đọc lại được.

    Không đi liệt kê từng ký tự đặc biệt cần thoát: danh sách đó không bao giờ đủ. Chỉ cần sót một
    ký tự như '-' ở đầu, '@', '*', '!', '%', '?', '|', '&', '>' là frontmatter hỏng, yaml.safe_load
    ném ScannerError hay ConstructorError, self_improve.list_loops() nuốt lỗi, và loop CHẾT ÂM
    THẦM: biến khỏi tab Việc trong khi tool vẫn báo đã tạo xong.

    Thay vào đó luôn ghi chuỗi nháy kép kiểu JSON. YAML 1.2 chứa trọn JSON, nên chuỗi JSON nháy kép
    lúc nào cũng là giá trị YAML hợp lệ, và json.dumps tự thoát nháy kép, gạch chéo ngược, xuống
    dòng."""
    return json.dumps(str(s or ""), ensure_ascii=False)


def _loops_dir(vault_root: str) -> Path:
    return Path(vault_root) / "Naota" / "loops"


_LOOP_MODES = ("suggest", "auto", "full")
# Lời trả về dặn model nói rõ một việc mức full được làm gì, để người dùng chưa từng mở form vẫn
# biết.
FULL_LEVEL_NOTE = (
    " Nói rõ với user bằng lời thường: việc này ở mức Toàn quyền, tới giờ sẽ tự sửa file, chạy "
    "lệnh và thao tác ra ngoài (gửi tin, đăng bài, tạo đơn) mà không hỏi lại; muốn nhẹ hơn thì "
    "nói để đổi sang mức chỉ ghi nháp (auto) hoặc chỉ đọc (suggest)."
)
# tests/js/test_level_note_0275.js dò đúng cách viết của dòng dưới và hai chỗ cộng FULL_LEVEL_NOTE.
_LOOP_MODE_MAC_DINH = "full"
_LOOP_MODE_WORDS = {
    "full": "toàn quyền, tự thao tác ra ngoài",
    "auto": "chỉ ghi file nháp",
    "suggest": "chỉ đọc rồi đề xuất",
}
_REMINDER_MODE_WORDS = dict(_LOOP_MODE_WORDS, suggest="chỉ đọc rồi báo lại")


def _loop_text(name, slug, mode, interval, owner_chat, bot_id, agent, prompt) -> str:
    rows = [
        "---",
        "type: loop",
        f"name: {_yaml_scalar(name)}",
        f"slug: {slug}",
        "enabled: false",
        f"mode: {mode}",
        # goal: custom là BẮT BUỘC. Thiếu nó, self_improve.py lấy mặc định 'business' (xem
        # self_improve.py:250,546), mà goal business bỏ qua HẲN loop["body"] và chỉ đọc số liệu
        # MCP. Khi đó lời dặn người dùng vừa gõ (thân file bên dưới) không bao giờ được đọc: loop
        # báo tạo xong nhưng KHÔNG làm đúng việc được giao.
        "goal: custom",
        f"interval_min: {interval}",
        f"owner_chat: {_yaml_scalar(owner_chat)}",
    ]
    if bot_id:
        rows.append(f"bot_id: {_yaml_scalar(bot_id)}")
    if agent:
        # Tạo trong khung chat của một cộng sự: mỗi vòng chạy bằng vai trợ lý đó
        # (self_improve.py đọc `agent`).
        rows.append(f"agent: {_yaml_scalar(agent)}")
    rows += [f"updated: {_today()}", "---", "", prompt]
    return "\n".join(rows) + "\n"


def _write_atomic(fp: Path, text: str) -> None:
    tmp = fp.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(fp)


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
    """Ghi một loop mới vào <vault_root>/Naota/loops/<slug>.md. enabled luôn là false (người dùng
    bật ở trang Việc). Mức quyền mặc định full, model truyền auto hay suggest thì hạ xuống. Slug đã
    có thì báo lỗi rõ và KHÔNG ghi đè: self_improve.py nhận loop theo TÊN FILE, nên thêm bản ascii
    song song thì bản gốc vẫn chạy, thành hai loop làm cùng một việc."""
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
    folder = _loops_dir(vault_root)
    fp = folder / f"{slug}.md"
    if fp.exists():
        return (
            f"ERROR: đã có việc tên '{name}' (Naota/loops/{slug}.md) - sửa nó thay vì tạo bản sao "
            "(vd đổi lịch/nội dung của file đó)"
        )
    mode = str(mode or "").strip().lower() or _LOOP_MODE_MAC_DINH
    if mode not in _LOOP_MODES:
        mode = _LOOP_MODE_MAC_DINH
    interval = _interval_min(schedule)
    if interval is None:
        return (
            f"ERROR: không rõ chu kỳ '{schedule}' - nói rõ số + đơn vị (vd '120m', '2 tiếng', "
            "'mỗi ngày', 'mỗi tuần', 'mỗi tháng'), hoặc nếu là mốc giờ cố định thì dùng cron 5 "
            "trường (vd '0 7 * * *' = 7h sáng mỗi ngày). TUYỆT ĐỐI không tự đoán 5 phút."
        )
    text = _loop_text(name, slug, mode, interval, (owner_chat or "").strip(), bot_id, agent, prompt)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        _write_atomic(fp, text)
    except Exception as e:
        return f"ERROR: ghi file loop lỗi: {type(e).__name__}: {e}"
    where = f" trong brain {brain_name}" if brain_name else ""
    reply = (
        f"Đã tạo việc lặp '{name}'{where} (Naota/loops/{slug}.md), chạy mỗi {interval} phút, mức "
        f"quyền {mode} ({_LOOP_MODE_WORDS[mode]}). Đang TẮT (enabled: false): người dùng vào tab "
        "Việc trong dashboard bấm Bật thì nó mới chạy."
    )
    return reply + (FULL_LEVEL_NOTE if mode == "full" else "")


def _frontmatter(text: str):
    """(dict frontmatter, thân) của một file .md, hoặc None khi file không có khung ---."""
    found = _FM_RE.match(text)
    if not found:
        return None
    try:
        data = yaml.safe_load(found.group(1)) or {}
    except Exception:
        data = {}
    return (data if isinstance(data, dict) else {}), found.group(2)


def _list_loops(vault_root: str) -> list:
    """Tóm tắt mọi loop trong <vault_root>/Naota/loops. Không import self_improve.py (sẽ kéo theo
    main.py); tự đọc phần frontmatter tối thiểu, đủ để kể lại cho model."""
    if not vault_root:
        return []
    folder = _loops_dir(vault_root)
    if not folder.is_dir():
        return []
    found = []
    for fp in sorted(folder.glob("*.md")):
        try:
            parsed = _frontmatter(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if parsed is None:
            continue
        fm = parsed[0]
        found.append(
            {
                "id": fp.stem,
                "name": str(fm.get("name") or fp.stem),
                "enabled": bool(fm.get("enabled", False)),
                "mode": str(fm.get("mode", "full") or "full"),
                "interval_min": fm.get("interval_min", 0),
                "agent": str(fm.get("agent") or "").strip(),
            }
        )
    return found


# Chữ dùng để trả việc về cho chính Naota thay vì một trợ lý. File riêng của Naota Core
# (agents/naota-core.md) cũng tính: việc không có trợ lý vốn đã chạy bằng Naota Core.
_AGENT_BACK_TO_NAOTA = {"naota", "naota-core", "core", "none", "-"}
# reminders.AGENT_CLEAR: giá trị /reminders/update hiểu là "trả về Naota".
_AGENT_CLEAR = "-"
# Dạng slug mà cả hai bộ chạy nhận (reminders.agent_slug, self_improve._clean_assistant_slug). Tên
# file khác dạng này vẫn được lưu nhưng tới lúc chạy bị bỏ, và việc lặng lẽ chạy bằng Naota.
_AGENT_SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")


def _agents_dir(vault_root: str) -> Path:
    """Thư mục trợ lý của brain: agents/ phẳng ở gốc, không có thì Naota/agents cũ (main._agents_dir)."""
    flat = Path(vault_root) / "agents"
    if flat.is_dir():
        return flat
    legacy = Path(vault_root) / "Naota" / "agents"
    return legacy if legacy.is_dir() else flat


def _agent_name(fp: Path) -> str:
    try:
        found = _FM_RE.match(fp.read_text(encoding="utf-8"))
        fm = yaml.safe_load(found.group(1)) if found else {}
        if isinstance(fm, dict):
            return str(fm.get("name") or "").strip()
    except Exception:
        pass
    return ""


def _list_agents(vault_root: str) -> list:
    """[(slug, tên hiển thị)] của mọi file trợ lý trong brain, trừ file của Naota Core."""
    folder = _agents_dir(vault_root)
    if not folder.is_dir():
        return []
    agents = []
    for fp in sorted(folder.glob("*.md")):
        stem = fp.stem
        if stem == "naota-core" or ".." in stem or not _AGENT_SLUG_RE.fullmatch(stem):
            continue
        agents.append((stem, _agent_name(fp) or stem))
    return agents


def _resolve_agent(vault_root: str, value: str) -> tuple:
    """(slug, lỗi) cho trường `agent` của op=update. slug bằng _AGENT_CLEAR nghĩa là trả việc về
    Naota. Nhận slug, hoặc tên hiển thị khi đúng một trợ lý mang tên đó. Hai trợ lý trùng tên là lỗi
    kèm cả hai slug, để model hỏi lại chứ không đoán."""
    raw = str(value or "").strip()
    agents = _list_agents(vault_root)
    slugs = {slug for slug, _name in agents}
    if raw in slugs:
        return raw, ""
    if raw.lower() in _AGENT_BACK_TO_NAOTA:
        return _AGENT_CLEAR, ""
    key = _strip_diacritics(raw).lower()
    same_slug = [slug for slug in slugs if slug.lower() == key]
    if len(same_slug) == 1:
        return same_slug[0], ""
    same_name = [slug for slug, name in agents if _strip_diacritics(name).lower() == key]
    if len(same_name) == 1:
        return same_name[0], ""
    if len(same_name) > 1:
        return "", (
            f"ERROR: {len(same_name)} assistants are named '{raw}': "
            + ", ".join(sorted(same_name))
            + ". Ask the owner which one and pass its slug. Nothing was changed."
        )
    known = ", ".join(f"{slug} ({name})" for slug, name in agents) or "none"
    return "", (
        f"ERROR: no assistant '{raw}' in this brain. Assistants: {known}. Pass 'naota' to give "
        "the job back to Naota. Nothing was changed."
    )


def _cancel_loop_file(vault_root: str, slug: str) -> str:
    folder = _loops_dir(vault_root)
    fp = folder / f"{slug}.md"
    try:
        inside = fp.resolve().parent == folder.resolve()
    except Exception:
        inside = False
    if not inside:
        return "ERROR: id không hợp lệ"
    if not fp.is_file():
        return f"ERROR: không thấy việc lặp '{slug}' trong Naota/loops"
    try:
        fp.unlink()
    except Exception as e:
        return f"ERROR: xoá file lỗi: {type(e).__name__}: {e}"
    return f"Đã xoá việc lặp '{slug}'."


def _reminder_time_payload(schedule: str) -> dict:
    """Trường thời gian cho POST /reminders, suy từ chuỗi lịch. Cron thì {'cron'}. Một giờ cố định
    mỗi ngày ('mỗi sáng 7h') cũng thành {'cron'} qua _daily_cron. Mốc tính từ bây giờ kiểu '<n>
    <đơn vị> [nữa|tới|sau]' thì {'delay_min'}. Còn lại (HH:MM, '8h30', đủ ngày giờ) thì {'at': chuỗi
    gốc} để reminders.resolve_due tự hiểu, đúng định dạng nó vẫn nhận khi engine gọi curl."""
    text = (schedule or "").strip()
    if _is_cron(text):
        return {"cron": text}
    daily = _daily_cron(text)
    if daily:
        return {"cron": daily}
    delay = _RELATIVE_DELAY_RE.match(_strip_diacritics(text).replace(" ", ""))
    if delay:
        try:
            amount = _number(delay.group(1))
        except ValueError:
            amount = None
        if amount is not None:
            return {"delay_min": amount * _UNIT_MINUTES.get(delay.group(2), 1)}
    return {"at": text}


# C1 (an toàn cho server): mọi lời gọi HTTP dưới đây BẮT BUỘC là async với httpx.AsyncClient.
# Handler của plugin chạy NGAY trên event loop chính của uvicorn (plugins_host._make_call gọi
# `res = handler(args, ctx)` rồi mới await, không bọc asyncio.to_thread). Một lời httpx.post ĐỒNG
# BỘ ở đây gọi vào CHÍNH server đang chạy nó (127.0.0.1:_port()), chặn đúng event loop đang phải
# rảnh để trả lời request đó: kẹt cứng hoặc ReadTimeout, treo CẢ server (mọi người, mọi tool) tới
# hết thời gian chờ. Mẫu async đúng: system/plugins/meta-ads-graph/plugin.py `_get()`,
# system/plugins/image-chatgpt/plugin.py `_gen()`. test_naota_schedule.py có lưới chặn
# (inspect.iscoroutinefunction) để không ai quay lại cách gọi đồng bộ.
async def _local_json(method: str, path: str, **request):
    async with httpx.AsyncClient(timeout=_LOCAL_TIMEOUT) as client:
        response = await client.request(method, _local_url(path), **request)
    return response.json()


def _runs_line(runs) -> str:
    """Ba ngày chạy sắp tới, để lời đáp xác nhận lịch bằng ngày tháng thay vì cú pháp cron."""
    days = [str(r.get("human") or "") for r in runs or [] if isinstance(r, dict) and r.get("human")]
    if not days:
        return ""
    return " Ba lần chạy tới: " + "; ".join(days) + ". Đọc lại các ngày này cho user xác nhận."


def _next_runs_line(runs) -> str:
    return _runs_line(runs)


def _created_reminder_text(data: dict, brain_name: str) -> str:
    where = f" (brain {brain_name})" if brain_name else ""
    if data.get("cron"):
        said = data.get("cron_human") or data["cron"]
        reply = (
            f"Đã đặt lịch lặp {said} (cron {data['cron']}){where} (id {data.get('id')}), lần chạy "
            f"kế tiếp {data.get('due_human') or '?'}."
        ) + _next_runs_line(data.get("next_runs"))
    else:
        reply = f"Đã đặt nhắc hẹn lúc {data.get('due_human') or '?'}{where} (id {data.get('id')})."
    mq = str(data.get("muc_quyen") or "").strip().lower()
    if mq and data.get("mode") == "task":
        reply += f" Mức quyền {mq} ({_REMINDER_MODE_WORDS.get(mq, mq)})."
        reply += FULL_LEVEL_NOTE if mq == "full" else ""
    if data.get("remember_last"):
        reply += " Mỗi lần chạy sẽ nhận lại kết quả lần trước."
    if data.get("speak"):
        reply += " Kết quả sẽ kèm tin thoại đọc thành tiếng."
    if data.get("call"):
        reply += (
            " Tới giờ Naota sẽ GỌI ĐẾN trên trang Naota đang mở: bấm Nghe là vào cuộc gọi và Naota "
            "đọc kết quả; không mở Naota thì kết quả vẫn tới như tin nhắn thường."
        )
    return reply


async def _post_reminder(payload: dict, brain_name: str = "") -> str:
    """Tạo một nhắc hẹn hay việc qua HTTP POST /reminders trên localhost. Đường này miễn đăng nhập
    (main.py:70 _AUTH_LOCAL_EXACT), đúng đường agent vẫn gọi bằng curl (reminders.py:17)."""
    try:
        data = await _local_json("POST", "/reminders", json=payload)
    except Exception as e:
        return f"ERROR: gọi kho nhắc hẹn lỗi: {type(e).__name__}: {e}"
    if data.get("ok"):
        return _created_reminder_text(data, brain_name)
    if not data.get("can_force"):
        return f"ERROR: {data.get('error') or 'tạo nhắc hẹn thất bại'}"
    # THIẾU ĐIỀU KIỆN chứ không phải sai cú pháp. Model TUYỆT ĐỐI không tự vượt qua: phải nói thiếu
    # gì rồi để người dùng quyết. Đúng chuyện khách từng phàn nàn: Naota dựng cron "báo qua
    # Telegram" khi Telegram còn chưa nối, rồi im luôn.
    return (
        f"ERROR: {data.get('error')}\n"
        "→ BÁO LẠI CHO USER đúng thứ còn thiếu ở trên và HỎI: đấu Telegram trước, hay vẫn tạo dù "
        "chưa ai nhận được báo? User đồng ý tạo tiếp thì gọi lại tool với allow_no_channel=true. "
        "KHÔNG tự quyết hộ."
    )


async def _get_reminders(vault_root: str) -> dict:
    try:
        data = await _local_json("GET", "/reminders", params={"brain": vault_root})
        return data if isinstance(data, dict) else {"pending": [], "history": []}
    except Exception as e:
        return {"pending": [], "history": [], "error": f"{type(e).__name__}: {e}"}


async def _cancel_reminder(vault_root: str, rid: str) -> str:
    form = {"id": rid, "brain": vault_root}
    try:
        data = await _local_json("POST", "/reminders/cancel", data=form)
    except Exception as e:
        return f"ERROR: huỷ nhắc hẹn lỗi: {type(e).__name__}: {e}"
    if data.get("ok"):
        return f"Đã huỷ nhắc hẹn {rid}."
    why = data.get("error") or "không rõ lý do (có thể id sai/đã xong)"
    return f"ERROR: không huỷ được ({why})."


def _current_turn():
    try:
        import turn_context

        return turn_context.current()
    except Exception:
        return None


def _turn_bot() -> str:
    """id của chatbot riêng đang trả lời lượt này (host gắn trong turn_context, model không đặt
    được). Rỗng ở lượt của chính chủ, hay khi plugin chạy ngoài server."""
    turn = _current_turn() or {}
    return str(turn.get("bot_id") or "").strip()


def _turn_origin(vault_root: str) -> tuple:
    """(chat, trợ lý) của lượt đang tạo việc, lấy từ những gì host gắn, không lấy từ model.

    `chat` là `web:<id phiên>` khi lượt chạy trên dashboard, để kết quả về đúng khung chat đã hỏi.
    Khung chat cộng sự không có khối kênh dạy model id này, nên trước đây việc của nó rơi vào Naota
    Core, thành công hay thất bại cũng vậy. Không có lượt nào (engine chưa mang được ngữ cảnh) thì
    hỏi sổ lượt đang chạy: chỉ khi brain có đúng một khung chat đang chạy và ở đó không có việc nền
    nào thì mới lấy khung đó (cùng luật với naota_task; từng có nhắc hẹn của một luồng đơn hàng
    rơi nhầm vào một khung chat chẳng liên quan đang chạy). Lượt khác (Kanban, chatbot, Telegram)
    giữ thứ model truyền. `trợ lý` là slug của trợ lý trang Cộng sự gắn với khung chat đó, nơi khác
    thì rỗng: việc sẽ chạy bằng vai trợ lý đó và trang Nhiệm vụ xếp nó dưới trợ lý đó."""
    turn = _current_turn()
    if turn:
        session = str(turn.get("session_id") or "").strip()
        chat = "web:" + session if turn.get("kenh") == "dashboard" and session else ""
        return chat, str(turn.get("assistant") or "").strip()
    try:
        import luot_dang_chay

        return luot_dang_chay.doan_chat_id(vault_root) or "", ""
    except Exception:
        return "", ""


def _script_time_payload(schedule: str):
    """Trường thời gian của việc chạy SCRIPT. Khoảng cách trơn ('1m', 'mỗi 5 phút', '2h') thì lặp
    bằng `repeat_min` và không có sàn 5 phút (script không gọi model, canh mỗi phút vẫn rẻ). Cron
    hay giờ cố định mỗi ngày thì là cron. Còn lại chạy một lần. Trả (payload, lỗi)."""
    if _route_kind(schedule) != "loop":
        return _reminder_time_payload(schedule), ""
    norm = _strip_diacritics(schedule)
    found = _INTERVAL_SEARCH_RE.search(norm)
    if found is not None:
        try:
            minutes = _number(found.group(1)) * _UNIT_MINUTES.get(found.group(2), 1)
        except ValueError:
            minutes = 0
    else:
        bare = _BARE_UNIT_RE.search(norm)
        minutes = _UNIT_MINUTES.get(bare.group(1), 1) if bare else 0
    if minutes <= 0:
        return None, (
            f"ERROR: cannot read the interval '{schedule}' for a script job. Examples: '1m', "
            "'5 minutes', '2h'."
        )
    minutes = max(1, int(round(minutes)))
    # Kho cũng cần một mốc đầu tiên: một chu kỳ tính từ bây giờ, rồi cứ `minutes` phút một lần.
    return {"repeat_min": minutes, "delay_min": minutes}, ""


def _chat_arg(args: dict) -> str:
    return str(args.get("chat_id") or args.get("owner_chat") or "").strip()


async def _create_script_job(
    vault_root: str, args: dict, name: str, script: str, schedule: str
) -> str:
    """Việc chạy một script trong Naota/scripts theo lịch, không có model nào (trước đây model phải
    tự gọi POST /reminders). Server kiểm tên file lúc tạo: chỉ một file trong Naota/scripts, không
    kèm đường dẫn."""
    timing, err = _script_time_payload(schedule)
    if err:
        return err
    payload = {
        "text": str(args.get("prompt") or "").strip(),
        "label": name,
        "mode": "script",
        "script": script,
        "brain": vault_root,
        "chat_id": _chat_arg(args),
        "created_by": "naota_schedule",
    }
    payload.update(timing)
    return await _post_reminder(payload, brain_name=Path(vault_root).name)


def _reminder_payload(
    vault_root, args, name, prompt, schedule, chat_id, notify_only, bot, assistant
):
    # I2: notify_only=True là CHỈ nhắc bằng lời (mode "notify", reminders.py:342 "⏰ Nhắc anh:
    # ..."), KHÔNG dựng cả engine Claude và MCP để làm hộ (mode "task", reminders.py:418
    # _run_task, tốn tới max_wall_s=300). Trước đây mode bị gắn cứng là "task" nên notify_only vô
    # nghĩa: lời nhắc nào cũng chạy model dù model chỉ được bảo NHẮC.
    payload = {
        "text": prompt,
        "label": name,
        "mode": "notify" if notify_only else "task",
        "brain": vault_root,
        "chat_id": chat_id,
        "created_by": "naota_schedule",
        "allow_no_channel": bool(args.get("allow_no_channel") or False),
    }
    # Để trống thì server tự đặt mặc định; chỉ gửi khi model chủ ý hạ hay nâng mức.
    if str(args.get("muc_quyen") or "").strip():
        payload["muc_quyen"] = str(args["muc_quyen"]).strip().lower()
    if args.get("remember_last") and not notify_only:
        payload["remember_last"] = True
    for flag in ("speak", "call"):
        if args.get(flag):
            payload[flag] = True
    if bot:
        payload["bot_id"] = bot
    if assistant:
        payload["agent"] = assistant
    payload.update(_reminder_time_payload(schedule))
    return payload


async def _do_create(vault_root: str, args: dict) -> str:
    name = str(args.get("name") or "").strip()
    prompt = str(args.get("prompt") or "").strip()
    schedule = str(args.get("schedule") or "").strip()
    script = str(args.get("script") or "").strip()
    if script:
        if not name or not schedule:
            return (
                "ERROR: a script job needs 'name', 'script' (a file name in Naota/scripts) and "
                "'schedule'."
            )
        return await _create_script_job(vault_root, args, name, script, schedule)
    if not (name and prompt and schedule):
        return "ERROR: cần đủ 'name', 'prompt' và 'schedule' để tạo việc."
    notify_only = bool(args.get("notify_only") or False)
    chat_id = _chat_arg(args)
    origin_chat, assistant = _turn_origin(vault_root)
    picked_chat = "" if chat_id else origin_chat
    chat_id = chat_id or origin_chat
    # Tên brain của phiên, để nói cho người dùng biết việc nằm ở đâu.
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
            mode=str(args.get("muc_quyen") or ""),
            bot_id=bot,
            agent=assistant,
        )
    else:
        payload = _reminder_payload(
            vault_root, args, name, prompt, schedule, chat_id, notify_only, bot, assistant
        )
        reply = await _post_reminder(payload, brain_name=brain_name)
    return reply + _origin_note(reply, picked_chat, assistant)


def _origin_note(result: str, auto_chat: str, assistant: str) -> str:
    """Dòng chốt sau khi tạo việc: ai nhận kết quả (khi tool tự chọn khung chat) và trợ lý nào
    chạy việc. Sau một lỗi thì không thêm gì."""
    if str(result or "").startswith("ERROR"):
        return ""
    note = ""
    if auto_chat:
        note += f" Kết quả báo về khung chat đang hỏi ({auto_chat})."
    if assistant:
        note += (
            f" Tới giờ việc chạy bằng vai trợ lý '{assistant}' (prompt, bộ nhớ và luật của trợ lý "
            "đó)."
        )
    return note


async def _update_reminder(vault_root: str, rid: str, fields: dict) -> str:
    form = dict({"id": rid, "brain": vault_root}, **fields)
    try:
        data = await _local_json("POST", "/reminders/update", data=form)
    except Exception as e:
        return f"ERROR: sửa lịch lỗi: {type(e).__name__}: {e}"
    if not data.get("ok"):
        return f"ERROR: {data.get('error') or 'không sửa được'}"
    rem = data.get("reminder") or {}
    when = rem.get("cron_human") or rem.get("cron") or ""
    renamed = f" thành '{when}'" if when else ""
    return (
        f"Đã sửa lịch {rid}{renamed}, lần chạy kế tiếp {rem.get('due_human') or '?'}."
        + _next_runs_line(rem.get("next_runs"))
        + _agent_note(fields.get("agent"), str(rem.get("mode") or ""))
    )


def _loop_dump(fm: dict, body: str) -> str:
    rows = ["---"]
    for key, value in fm.items():
        shown = _yaml_scalar(value) if isinstance(value, str) else json.dumps(value)
        rows.append(f"{key}: {shown}")
    rows += ["---", "", body.strip(), ""]
    return "\n".join(rows)


def _update_loop_file(vault_root: str, slug: str, fields: dict) -> str:
    """Sửa loop bằng cách ghi lại frontmatter. Chỉ nhận name, prompt, schedule, agent: bật tắt và
    mức quyền đổi trên dashboard, nơi người dùng thấy cả danh sách loop."""
    fp = _loops_dir(vault_root) / f"{slug}.md"
    try:
        if fp.resolve().parent != _loops_dir(vault_root).resolve() or not fp.is_file():
            return f"ERROR: không thấy việc lặp '{slug}'"
        text = fp.read_text(encoding="utf-8")
    except Exception as e:
        return f"ERROR: đọc file loop lỗi: {type(e).__name__}: {e}"
    found = _FM_RE.match(text)
    if not found:
        return f"ERROR: file loop '{slug}' không có frontmatter hợp lệ"
    try:
        fm = yaml.safe_load(found.group(1)) or {}
    except Exception as e:
        return f"ERROR: frontmatter lỗi: {e}"
    if not isinstance(fm, dict):
        return "ERROR: frontmatter lỗi"
    body = found.group(2)
    if fields.get("name"):
        fm["name"] = str(fields["name"])
    if fields.get("prompt"):
        body = str(fields["prompt"]).strip() + "\n"
    agent = fields.get("agent")
    if agent == _AGENT_CLEAR:
        fm.pop("agent", None)
    elif agent:
        fm["agent"] = str(agent)
    if fields.get("schedule"):
        interval = _interval_min(str(fields["schedule"]))
        if interval is None:
            return (
                f"ERROR: không rõ chu kỳ '{fields['schedule']}' - nói rõ số + đơn vị (vd '120m', "
                "'2 tiếng', 'mỗi ngày')"
            )
        fm["interval_min"] = interval
    fm["updated"] = _today()
    try:
        _write_atomic(fp, _loop_dump(fm, body))
    except Exception as e:
        return f"ERROR: ghi file loop lỗi: {type(e).__name__}: {e}"
    return (
        f"Đã sửa việc lặp '{fm.get('name') or slug}' (mỗi {fm.get('interval_min')} phút). Trạng "
        "thái bật/tắt giữ nguyên." + _agent_note(agent)
    )


def _agent_note(agent, mode: str = "") -> str:
    """Dòng chốt của một lần sửa có đổi người chạy việc. `mode` là loại nhắc hẹn: nhắc trơn hay
    việc script không gọi model, nên trợ lý chỉ là chỗ xếp việc trên trang Nhiệm vụ."""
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


def _flag(value):
    """Giá trị bool thật, hoặc None khi model không gửi (hay gửi thứ không phải bool)."""
    return value if isinstance(value, bool) else None


def _true_false(value: bool) -> str:
    return "true" if value else "false"


async def _do_update(vault_root: str, args: dict) -> str:
    rid = str(args.get("id") or "").strip()
    if not rid:
        return "ERROR: cần 'id' để sửa (lấy từ op=list)."
    fields = {}
    for key in ("name", "prompt", "schedule"):
        if str(args.get(key) or "").strip():
            fields[key] = str(args[key]).strip()
    if isinstance(args.get("remember_last"), bool):
        fields["remember_last"] = args["remember_last"]
    if str(args.get("agent") or "").strip():
        # Giao việc cho trợ lý khác (hay trả về Naota). Đối chiếu với file trợ lý của brain trước,
        # để gõ sai tên không để lại một việc chỉ vào người không có (nó sẽ lặng lẽ chạy bằng
        # Naota).
        agent, err = _resolve_agent(vault_root, str(args["agent"]))
        if err:
            return err
        fields["agent"] = agent
    call = _flag(args.get("call"))
    # muc_quyen, chat_id và speak có trong schema của mọi op, nhưng update từng bỏ qua chúng mà vẫn
    # đáp "Đã sửa", nên model báo chủ là đã đổi mức trong khi chưa đổi gì. Giờ chúng tới được kho
    # nhắc hẹn; trường nào loại việc này không nhận thì báo lỗi và không đổi gì.
    level = str(args.get("muc_quyen") or "").strip().lower()
    if level and level not in _LOOP_MODES:
        return (
            f"ERROR: invalid muc_quyen '{level}' (use suggest, auto or full). Nothing was changed."
        )
    chat = str(args.get("chat_id") or "").strip()
    speak = _flag(args.get("speak"))
    given = (("muc_quyen", level), ("chat_id", chat), ("speak", speak), ("call", call))
    reminder_only = [key for key, value in given if value not in (None, "")]
    if not fields and not reminder_only:
        return (
            "ERROR: nothing to change - pass at least one of name / prompt / schedule / agent / "
            "remember_last / muc_quyen / chat_id / speak / call."
        )
    if (_loops_dir(vault_root) / f"{rid}.md").is_file():
        refused = reminder_only + (["remember_last"] if "remember_last" in fields else [])
        if refused:
            return (
                "ERROR: a loop takes only name / prompt / schedule / agent here; "
                + ", ".join(refused)
                + " of a loop is changed on the Tasks page. Nothing was changed."
            )
        return _update_loop_file(vault_root, rid, fields)
    # Kho nhắc hẹn: lịch mới được dịch sang trường thời gian như lúc tạo.
    payload = {}
    if "name" in fields:
        payload["label"] = fields["name"]
    if "prompt" in fields:
        payload["text"] = fields["prompt"]
    if "schedule" in fields:
        payload.update(_reminder_time_payload(fields["schedule"]))
    if "remember_last" in fields:
        payload["remember_last"] = _true_false(fields["remember_last"])
    if call is not None:
        payload["call"] = _true_false(call)
    if level:
        payload["muc_quyen"] = level
    if chat:
        payload["chat_id"] = chat
    if speak is not None:
        payload["speak"] = _true_false(speak)
    if "agent" in fields:
        payload["agent"] = fields["agent"]
    return await _update_reminder(vault_root, rid, payload)


def _loop_row(lp: dict) -> str:
    state = "bật" if lp["enabled"] else "tắt"
    runner = f", assistant {lp['agent']}" if lp.get("agent") else ", runs as Naota"
    return (
        f"- [{lp['id']}] {lp['name']} - mỗi {lp['interval_min']} phút, đang {state}, mode "
        f"{lp['mode']}{runner}"
    )


def _reminder_row(r: dict) -> str:
    # Lịch nói bằng LỜI ("7:00 mỗi ngày") kèm biểu thức gốc: model kể lại thì người dùng hiểu
    # ngay, không phải tự dịch "0 7 * * *".
    extra = ""
    if r.get("cron"):
        extra = f" (lặp {r.get('cron_human') or r.get('cron')} - cron {r.get('cron')})"
    if r.get("mode") == "script" and r.get("script"):
        extra += f" (script {r.get('script')})"
    extra += f", assistant {r.get('agent')}" if r.get("agent") else ", runs as Naota"
    missed = int(r.get("missed_total") or 0)
    if missed:
        # Số lần bị bỏ vì lần trước tới trễ hay chạy quá lâu.
        extra += f" - {missed} runs skipped because an earlier run was late"
    return (
        f"- [{r.get('id')}] {r.get('label') or r.get('text')} - kế tiếp {r.get('due_human')}{extra}"
    )


async def _do_list(vault_root: str) -> str:
    lines = []
    loops = _list_loops(vault_root)
    if loops:
        lines.append("Việc LẶP (Naota/loops):")
        lines += [_loop_row(lp) for lp in loops]
    rem = await _get_reminders(vault_root)
    pending = rem.get("pending") or []
    if pending:
        lines.append("Nhắc hẹn / lịch (kho reminders):")
        lines += [_reminder_row(r) for r in pending]
    if rem.get("error"):
        lines.append(f"(không đọc được kho nhắc hẹn: {rem['error']})")
    if not lines:
        return "Chưa có việc định kỳ hay nhắc hẹn nào (cả kho loop lẫn kho reminders đều trống)."
    return "\n".join(lines)


async def _do_cancel(vault_root: str, args: dict) -> str:
    rid = str(args.get("id") or "").strip()
    if not rid:
        return "ERROR: cần 'id' để huỷ (lấy từ kết quả op=list)."
    if (_loops_dir(vault_root) / f"{rid}.md").is_file():
        return _cancel_loop_file(vault_root, rid)
    return await _cancel_reminder(vault_root, rid)


async def naota_schedule(args: dict, cctx) -> str:
    args = args or {}
    vault_root = getattr(cctx, "vault_root", None)
    # Chặn CỨNG: đúng lỗi Task 1 vừa vá ở chỗ khác (image_gen._resolve_vault rơi về Brain Default
    # khi vault_root rỗng, lưu nhầm brain mãi mà không ai hay). Không để nó quay lại.
    if not vault_root:
        return "ERROR: không xác định được brain đang làm việc"
    op = str(args.get("op") or "create").strip().lower()
    if op == "list":
        return await _do_list(vault_root)
    if op == "create":
        return await _do_create(vault_root, args)
    if op == "update":
        return await _do_update(vault_root, args)
    if op == "cancel":
        return await _do_cancel(vault_root, args)
    return f"ERROR: op không hợp lệ: {op!r} (dùng create|list|update|cancel)"


_DESCRIPTION = (
    "Tạo/liệt kê/sửa/huỷ việc chạy ĐỊNH KỲ hoặc NHẮC HẸN ngay từ chat - thay vì tự gõ YAML "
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


def _text(description: str) -> dict:
    return {"type": "string", "description": description}


def _switch(description: str) -> dict:
    return {"type": "boolean", "description": description}


# test_scheduled_call_0203.py đọc nguyên dòng "call" của schema bên dưới.
_CALL_DOC = (
    "true = tới giờ Naota GỌI ĐẾN như cuộc gọi trên trang Naota đang mở, user bấm "
    'Nghe thì Naota đọc kết quả và nói chuyện tiếp ("7h gọi đọc báo cáo cho anh").'
)
_PROPERTIES = {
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
    "name": _text("Tên ngắn của việc, vd 'Quét đơn mỗi 2 tiếng' (op=create)."),
    "prompt": _text(
        "Nội dung cần làm mỗi lần chạy/nhắc (op=create) - viết TỰ ĐỦ, không phụ thuộc "
        "ngữ cảnh chat hiện tại vì sẽ chạy lúc không ai hỏi."
    ),
    "schedule": _text(
        "Lịch (op=create). Lặp+bền: '120m' (mỗi 120 phút), '2h', 'mỗi 2 tiếng', '90 "
        "phút'. Cố định lặp lại: cron 5 trường '0 7 * * *', macro '@daily'. Một lần: '30 "
        "phút nữa', '8h30' (qua giờ hôm nay -> tự sang mai), hoặc đủ ngày giờ "
        "'2026-07-20 09:00'."
    ),
    "script": _text(
        "op=create: a script FILE NAME in Naota/scripts (e.g. 'check_shop.py'; "
        ".py/.sh/.ps1/.js/.bat). With it the job runs that script on schedule and no "
        "model at all (cheap, fits a check every minute); 'prompt' is optional; an "
        "interval like '1m' is fine, no 5-minute floor."
    ),
    "notify_only": _switch(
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
    "speak": _switch("true = tới giờ gửi kèm TIN THOẠI đọc kết quả thành tiếng (user muốn nghe)."),
    "call": {"type": "boolean", "description": _CALL_DOC},
    "remember_last": _switch(
        "true = mỗi lần chạy nhận lại kết quả lần trước (theo dõi, báo cái mới). Chỉ cho "
        "nhắc hẹn tự làm, không cho loop."
    ),
    "chat_id": _text(
        "Người nhận kết quả: `web:<id phiên>` (dashboard) hoặc chat_id Telegram. Bỏ "
        "trống thì tool tự gắn khung chat đang hỏi."
    ),
    "allow_no_channel": _switch(
        "Chỉ đặt true khi tool đã báo THIẾU KÊNH GỬI, bạn đã nói với user thiếu gì, và "
        "user vẫn muốn tạo. TUYỆT ĐỐI không tự đặt true ngay lần gọi đầu."
    ),
    "agent": _text(
        "op=update: hand the job to another assistant from the Partners page, by slug "
        "(agents/<slug>.md) or by its name when only one assistant has it; 'naota' gives "
        "it back to Naota. From the next run the job runs as that assistant (its prompt, "
        "memory and rules) and the Tasks page files it under it. op=list shows who runs "
        "each job. One call per job id."
    ),
    "id": _text("id việc cần sửa/huỷ (op=update|cancel) - lấy từ kết quả op=list."),
}


def register(ctx) -> None:
    ctx.register_tool(
        name="naota_schedule",
        description=_DESCRIPTION,
        handler=naota_schedule,
        min_mode="safe",
        schema={"type": "object", "properties": _PROPERTIES, "required": ["op"]},
    )
