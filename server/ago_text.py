"""Find "4 phút trước", "yesterday", "vừa xong" in lines: time that drifts by itself.

A span like "còn 6 ngày" or "bảo hành 18 tháng" is not drifting time and stays.
"""
import re
from bisect import bisect_right

CUT_SEEN = 3          # imposed: characters of a cut phrase that still make it time
_TAIL = 60            # longest cut phrase worth looking at, "cách đây chỉ khoảng hơn mười lăm phút"

_FILLERS = ("khoảng", "chừng", "tầm", "cỡ", "độ", "hơn", "gần", "trên", "dưới", "chưa đến", "chưa tới", "chưa đầy",
            "chỉ", "mới", "vào", "từ", "lúc", "about", "around", "approximately", "over", "more than",
            "almost", "nearly", "less than", "under", "~", "≈", ">", "<")
_COUNTS = ("một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười một", "mười hai", "mười lăm",
           "mười", "hai mươi", "ba mươi", "vài ba", "vài", "mấy", "nửa", "half an", "half a", "a few", "a couple of",
           "a couple", "couple of", "an", "a", "one", "two", "three", "four", "five", "six", "seven", "eight",
           "nine", "ten", "eleven", "twelve", "few", "several")
_UNITS = ("giây", "phút", "giờ", "tiếng", "ngày", "hôm", "tuần", "tháng", "quý", "năm",
          "seconds?", "minutes?", "hours?", "days?", "weeks?", "months?", "years?")
_SHORT = ("secs?", "mins?", "hrs?", "wks?", "mos?", "yrs?", "ph", "th", "s", "m", "h", "d", "w", "y", "p", "g", "n", "t")
_ALONE = ("hôm qua", "hôm nay", "hôm kia", "hôm trước", "hôm nọ", "tuần trước", "tuần rồi", "tháng trước", "tháng rồi",
          "năm trước", "năm ngoái", "sáng nay", "trưa nay", "chiều nay", "tối nay", "đêm qua", "tối qua", "chiều qua",
          "sáng qua", "vừa xong", "vừa mới đây", "vừa mới", "vừa rồi", "vừa nãy", "mới đây", "ban nãy", "lúc nãy",
          "yesterday", "today", "last night", "last week", "last month", "last year", "this morning",
          "just now", "moments ago", "a moment ago")
_DONE = ("đăng", "cập nhật", "bình luận", "đánh giá", "trả lời", "hỏi", "xem", "mua", "đặt", "chia sẻ", "gửi", "bán",
         "về", "lên", "nhận", "thêm", "truy cập", "online", "posted", "updated", "added", "bought", "listed", "sold",
         "ordered", "reviewed", "commented", "replied", "joined", "viewed")


def _any(words):
    return "(?:" + "|".join(sorted(words, key=len, reverse=True)) + ")"


_FILL = rf"(?:{_any(_FILLERS)}\s*){{0,3}}"
_NUM = rf"(?:[0-9]{{1,3}}(?:[.,][0-9])?\s?\+?|{_any(_COUNTS)}(?!\w))"
_UNIT, _BOTH = _any(_UNITS) + r"(?!\w)", _any(_UNITS + _SHORT)
_SPAN = rf"{_NUM}\s*{_BOTH}(?:(?:\s*(?:,|và|and))?\s*{_NUM}\s*{_BOTH}){{0,2}}(?:\s*[0-9]{{1,2}})?(?:\s+rưỡi)?"
_CLOCK = r"(?:,?\s+(?:lúc|at)?\s*[0-9]{1,2}[:h][0-9]{2}(?:\s?[ap]m)?)?"
# "2 ngày trước khi giao" counts from an event, not from now.
_BEFORE = (r"(?:ago|(?:về\s+)?trước(?:\s+đây)?(?!\s+(?:khi|ngày|giờ|lúc|hạn|tết|lễ|kỳ|kì|chuyến|khởi|buổi|"
           r"bữa|sự)(?!\w)))(?!\w)")
_PAST = re.compile(
    rf"(?<![\w.,]){_FILL}(?:{_SPAN}\s*{_BEFORE}|{_any(_ALONE)}(?!\w){_CLOCK}"
    rf"|cách\s+(?:đây|nay)\s+{_FILL}{_NUM}\s*{_UNIT}(?:\s+rưỡi)?"
    rf"|(?:vừa(?: mới)?|just)(?= {_any(_DONE)}(?!\w)))")
_HINTS = re.compile(r"trước|ago|cách đây|cách nay|vừa|just|hôm|rồi|năm ngoái|qua|nay|nãy|mới đây|yesterday|today|last|this")


def _begun(words):
    """Pattern for any beginning of any of the words, up to the end of the text."""
    starts = set()
    for word in words:
        word = word.replace("?", "")
        starts.update(word[:n] for n in range(1, len(word) + 1))
    return "(?:" + "|".join(re.escape(s) for s in sorted(starts, key=len, reverse=True)) + r")\s?\Z"


_CUT = re.compile(
    rf"(?<![\w.,])(?:{_FILL}(?:{_NUM}\s*{_BOTH}\s+{_begun(['trước đây', 'ago'])}|{_NUM}\s*{_begun(_UNITS + _SHORT)}"
    rf"|[0-9]{{1,2}}\s?\Z|{_begun(_COUNTS + _ALONE + _FILLERS)})"
    rf"|{_begun(['cách đây', 'cách nay'])}"
    rf"|cách\s+(?:đây|nay)\s+{_FILL}(?:{_NUM}\s*{_begun(_UNITS)}|[0-9]{{1,2}}\s?\Z|{_begun(_COUNTS + _FILLERS)}))")


def _split_groups(lines):
    """Runs of neighbouring lines worth scanning; a number may sit up to two lines above its unit."""
    wanted = set()
    for at, line in enumerate(lines):
        if _HINTS.search(line):
            wanted.update(range(max(0, at - 2), at + 1))
    run = []
    for at in sorted(wanted):
        if run and at != run[-1] + 1:
            yield run
            run = []
        run.append(at)
    if run:
        yield run


def without_time(lines, is_cut):
    """(lines without their drifting time, set of indexes that had some).

    Lines must be lower case. is_cut(index) says a line was shortened when stored."""
    out, timed, split_heads = list(lines), set(), {}
    for run in _split_groups(lines):
        text, starts = "", []
        for at in run:
            starts.append(len(text))
            text += lines[at] + "\n"
        if not _PAST.search(text):
            continue

        def blank(m, run=run, starts=starts, text=text):
            first = bisect_right(starts, m.start()) - 1
            crossed = m.group().count("\n")
            timed.update(run[first:first + crossed + 1])
            if crossed:
                split_heads.setdefault(text[starts[first]:m.start()], run[first])
            return " " + "\n" * crossed + " "

        for at, line in zip(run, _PAST.sub(blank, text).split("\n")):
            out[at] = line
    for at, line in enumerate(lines):
        if at in timed:
            out[at] = " ".join(out[at].split())
        elif split_heads:
            # Stored pages keep "phút trước" once, so later "Đăng 7" lines stand without it.
            m = re.search(r"(?<![\w.,])[0-9]{1,2}$", line)
            if m and split_heads.get(line[:m.start()], at) < at:
                out[at] = line[:m.start()].strip()
                timed.add(at)
        if is_cut(at):
            shift = max(0, len(line) - _TAIL)
            m = _CUT.search(line, shift)
            if m and m.end() - m.start() >= CUT_SEEN:
                kept = " ".join(out[at].split())
                tail = " ".join(m.group().split())
                if kept.endswith(tail):
                    out[at] = kept[:len(kept) - len(tail)].strip()
                    timed.add(at)
    return out, timed
