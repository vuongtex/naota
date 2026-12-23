"""Words that tell a model what an edit did, or why it was refused."""
import re
from difflib import SequenceMatcher

from line_diff import LINE_CAP, WORD, opcodes, render
from text_edit import PLACES

DIFF_CAP = 4_000        # imposed: characters of the shown difference
HEADING = 100           # characters shown of the heading a place stands under
NEAR = 3                # closest lines shown when a passage is not found
_SCORED = 10            # lines compared letter by letter after the word filter
_LIKE = 0.5             # lines less alike than this are not shown
_LONG = 600             # characters of a line that are compared
_SMALL = 4_000          # lines; without any shared word a file up to this size is compared line by line
_HEAD = re.compile(r"\s*(?:export\s+|default\s+|public\s+|private\s+|protected\s+|static\s+|async\s+|pub\s+)*"
                   r"(?:def|class|function|func|fn|interface|struct|enum|impl|module|namespace|sub)\b\s*[\w$.]*"
                   r"|\s*(?:const|let|var)\s+[\w$]+\s*=\s*(?:async\s*)?(?:function|\(|\w+\s*=>)|\[[^\]]+\]\s*$|#{1,6} ")
_WORDS = re.compile(r"\w+")
_LONG_WORD = re.compile(r"\w+(?:[.,]\d+)*")

HOW = {
    "indent": ("thụt lề", "indentation"), "spaces": ("khoảng trắng", "spacing"),
    "typography": ("dấu nháy, gạch hay ba chấm kiểu chữ in", "typographic quotes, dashes or dots"),
    "numbers": ("có dính số dòng", "it carried line numbers"),
    "escapes": ("xuống dòng viết thành hai ký tự", "line feeds were written as two characters"),
    "end": ("file không có xuống dòng cuối", "the file has no final newline"),
}


def _show(line, cap=LINE_CAP):
    line = line.strip()
    return line if len(line) <= cap else line[:cap] + "..."


def block_of(src, ln):
    """The function, section or heading that holds line index `ln`."""
    prose = src.name.lower().endswith((".md", ".markdown"))
    width = len(src.lines[ln]) - len(src.lines[ln].lstrip())
    for k in range(ln, -1, -1):
        line = src.lines[k][:LINE_CAP]
        if not line.strip():
            continue
        ind = len(line) - len(line.lstrip())
        if (prose or line[0] == "[" or ind < width or k == ln) and _HEAD.match(line):
            if prose == bool(re.match(r"#{1,6} ", line)):
                return _show(line, HEADING)
        width = min(width, ind) if not prose else width
    return ""


def _nearest(src, old):
    """[(line index, line)] most like the most telling line of `old`."""
    want = max((s.strip() for s in old.split("\n")), key=lambda s: len(set(_WORDS.findall(s[:_LONG]))))[:_LONG]
    words = set(_WORDS.findall(want.lower()))
    if not words:
        return want, []
    scored = []
    for i, line in enumerate(src.lines):
        got = set(_WORDS.findall(line[:_LONG].lower()))
        if words & got:
            scored.append((len(words & got) / len(words | got), -i))
    scored.sort(reverse=True)
    if not scored and len(src.lines) <= _SMALL:
        scored = [(0, -i) for i, line in enumerate(src.lines) if line.strip()]
    else:
        scored = scored[:_SCORED]
    close = [(SequenceMatcher(None, want, src.lines[-i].strip()[:_LONG], False).ratio(), i) for _, i in scored]
    close.sort(reverse=True)
    return want, [-i for r, i in close[:NEAR] if r >= _LIKE]


def _gap(want, line, pick):
    line = line.strip()
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, want, line[:_LONG], False).get_opcodes():
        if tag != "equal":
            return pick("đoạn gửi có %r, file có %r", "sent %r, the file has %r") % (want[i1:i2][:WORD], line[j1:j2][:WORD])
    return pick("dòng này giống, chỗ khác nằm ở dòng bên cạnh", "this line is the same; the difference is in a line next to it")


def refusal(res, old, new, pick, secret=False):
    """One reason per case. With `secret` nothing of the file is quoted."""
    src, why = res.src, res.why
    line_word = pick("dòng", "line")
    if why == "many":
        rows = []
        for a, _ in res.places[:PLACES]:
            ln = src.line_at(a)
            where = "" if secret else block_of(src, ln)
            rows.append("- %s %d%s" % (line_word, ln + 1, pick(" (trong: %s)", " (inside: %s)") % where if where else ""))
        more = res.count - len(rows)
        if more > 0:
            rows.append(pick("- và %d chỗ nữa", "- and %d more") % more)
        return pick("Đoạn cũ khớp %d chỗ nên chưa sửa gì:\n%s\nThêm vài dòng xung quanh vào old_string để chỉ còn một chỗ, "
                    "hoặc đặt replace_all=true để thay tất cả.",
                    "old_string matches %d places, nothing was changed:\n%s\nAdd surrounding lines to old_string so only one "
                    "place fits, or set replace_all=true.") % (res.count, "\n".join(rows))
    if why == "number_place":
        real = ", ".join(str(src.line_at(a) + 1) for a, _ in res.places[:PLACES])
        return pick("Số dòng chép kèm không khớp với file: đoạn này thật ra bắt đầu ở dòng %s. Đọc lại rồi gửi lại.",
                    "The copied line numbers do not fit the file: this passage starts at line %s. Read again and resend.") % real
    if why == "missing":
        return _missing(src, old, new, pick, secret)
    text = {
        "empty": ("old_string đang trống. Chép đoạn cần thay vào đó.", "old_string is empty. Copy the passage to replace."),
        "same": ("old_string và new_string giống nhau, không có gì để sửa.", "old_string and new_string are the same."),
        "nothing": ("new_string đã có sẵn đúng chỗ đó trong file, không ghi gì.",
                    "new_string is already there in the file; nothing was written."),
        "unclear": ("Đoạn cũ hiểu được theo nhiều cách. Đọc lại file rồi chép nguyên văn, không kèm số dòng.",
                    "old_string can be read in several ways. Read the file and copy the passage word for word, without line numbers."),
        "escapes": ("Không rõ \\n, \\t, \\\" nào là ký tự thật, nên chưa sửa. Gửi xuống dòng thật thay cho hai ký tự \\n.",
                    "It is unclear which \\n, \\t or \\\" are real characters. Send real line breaks instead of the two characters \\n."),
        "numbers": ("Số dòng trong đoạn gửi không đều, không khớp nhau, hoặc chỉ có ở vài dòng. Gửi lại không kèm số dòng.",
                    "The line numbers in the text are uneven, do not agree, or stand on some lines only. Resend without line numbers."),
        "unicode": ("Nhìn thì giống nhưng chữ có dấu được ghép theo kiểu Unicode khác (dựng sẵn và tổ hợp). "
                    "Đọc file rồi chép đúng chữ của file.",
                    "It looks the same, but accented letters use another Unicode form (composed versus combining). "
                    "Read the file and copy its own characters."),
        "indent": ("Tìm thấy ở dòng {n} nhưng thụt lề khác, không chắc phải dịch đoạn mới thế nào. Đọc lại rồi gửi đúng thụt lề.",
                   "Found at line {n} with another indentation, and it is not certain how to move the new text. "
                   "Read it and send the real indentation."),
        "mixed_indent": ("Đoạn này còn ở dòng {n} với thụt lề kiểu khác, nên chưa thay chỗ nào. Sửa từng chỗ một.",
                         "The passage also stands at line {n} with another indentation, so nothing was replaced. Edit one place at a time."),
        "from_line_start": ("Không rõ các dòng thêm sau dòng {n} thụt lề từ đâu. Gửi cả hai đoạn từ đầu dòng, đủ thụt lề.",
                            "It is unclear how the lines added after line {n} are indented. Send both texts from the start of the "
                            "line, with full indentation."),
        "whole_line": ("Đoạn cũ chỉ là một phần của dòng {n} và lệch khoảng trắng, còn đoạn mới có nhiều dòng. Gửi cả dòng.",
                       "old_string is only part of line {n} with other spacing, while new_string has several lines. Send the whole line."),
        "cut": ("Đoạn cũ cắt ngang một biểu thức ở dòng {n} và lệch khoảng trắng. Gửi cả dòng.",
                "old_string cuts through an expression at line {n} and its spacing differs. Send the whole line."),
        "quotes": ("Không rõ dấu nháy cong nào trong new_string là của mã. Dùng nháy thẳng cho mã.",
                   "It is unclear which curly quotes in new_string belong to the code. Use straight quotes for code."),
    }[why]
    return pick(*text).replace("{n}", str(res.line))


def _missing(src, old, new, pick, secret):
    head = pick("Không thấy old_string trong file, chưa sửa gì.", "old_string is not in the file; nothing was changed.")
    at = src.text.find(new.replace("\r\n", "\n")) if new.strip() else -1
    if at >= 0:
        return head + " " + pick("new_string thì đang có ở dòng %d; xem chỗ đó đã đúng ý chưa.",
                                 "new_string does stand at line %d; check whether that is what you want.") % (src.line_at(at) + 1)
    if secret:
        return head + " " + pick("Đọc lại file rồi chép nguyên văn.", "Read the file and copy the passage word for word.")
    want, near = _nearest(src, old)
    if not near:
        return head + " " + pick("Cũng không có dòng nào gần giống. Đọc lại file.", "No line is even close. Read the file again.")
    rows = ["%d|%s\n   (%s)" % (i + 1, _show(src.lines[i]), _gap(want, src.lines[i], pick)) for i in near]
    return head + " " + pick("Gần giống nhất:", "Closest lines:") + "\n" + "\n".join(rows)


def success(res, pick, name, secret=False):
    text = pick("Đã sửa %d chỗ trong %s.", "Changed %d place(s) in %s.") % (res.count, name)
    if res.how:
        text += " " + pick("Đoạn cũ không đúng nguyên văn, khác ở: %s.", "old_string was not word for word; it differed in: %s.") \
            % ", ".join(pick(*HOW[h]) for h in sorted(res.how))
    if secret:
        return text + " " + pick("File này có chứa khoá nên không trích dòng nào ra đây.",
                                 "This file holds secrets, so no line of it is quoted here.")
    words = _inside_words(res)
    if words:
        text += "\n" + pick("Chú ý: chỗ vừa thay nằm giữa %s. Xem lại có đúng ý không.",
                            "Note: the replaced text was part of %s. Check that this is what you meant.") % ", ".join(words)
    return text + "\n" + edit_diff(res, pick)


def _inside_words(res):
    out = []
    text = res.src.text
    for a, b, _ in res.cuts:
        ln = res.src.line_at(a)
        lo, hi = max(res.src.starts[ln], a - WORD), min(len(text), b + WORD)
        for m in _LONG_WORD.finditer(text, lo, hi):
            crosses = (m.start() < a < m.end()) or (m.start() < b < m.end())
            if crosses and len(out) < PLACES and "`%s`" % m.group() not in out:
                out.append("`%s`" % m.group())
    return out


def edit_diff(res, pick):
    """Difference of an edit, built from the known places instead of comparing two whole files."""
    src = res.src
    after = res.text.lstrip("\ufeff").replace("\r\n", "\n").split("\n")
    if len(after) > 1 and not after[-1]:
        after.pop()
    groups = []     # [first line, last line, lines gained]; places that share a line go together
    for a, b, s in res.cuts:
        i1, i2, gain = src.line_at(a), src.line_at(b), s.count("\n") - src.text.count("\n", a, b)
        if groups and i1 <= groups[-1][1]:
            groups[-1][1] = max(i2, groups[-1][1])
            groups[-1][2] += gain
        else:
            groups.append([i1, i2, gain])
    changes, moved = [], 0
    for i1, i2, gain in groups:
        was, now = src.lines[i1:i2 + 1], after[i1 + moved:i2 + 1 + moved + gain]
        changes += [(a + i1, b + i1, c + i1 + moved, d + i1 + moved) for a, b, c, d in opcodes(was, now)]
        moved += gain
    return render(src.lines, after, DIFF_CAP, pick("(đã cắt bớt phần khác nhau)", "(difference cut here)"), changes)
