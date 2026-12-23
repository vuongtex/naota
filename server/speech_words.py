"""The names to listen for, and the instant repair of names heard wrong. Pure text in, text out: no AI.

A repair happens when a run of words sounds like a listed name AND nothing says it is something else:
a person being talked about, everyday words side by side, a protected word, a path. In doubt, the
owner's words stay.
"""
import re
import unicodedata
from functools import lru_cache

from speech_checks import EN_GLUE, VI_PLAIN
from speech_sounds import (SOUND_LOOSE, SOUND_SLIP, distance, is_protected, is_syllable, onset_gap, sounds, spelling_key, spoken_forms, strip_marks,
                           too_short, verbatim_spans, weight)

ASSISTANT = "Naota"
PRODUCTS = ["Anthropic", "Antigravity", "ChatGPT", "Claude", "Codex", "DeepSeek", "Gemini", "Grok", "Groq", "Ollama",
            "OpenAI", "OpenRouter", "Telegram", "Whisper"]
HINT_EXTRAS = ["GitHub Actions", "deploy", "landing page", "website", "content", "marketing", "email", "fanpage",
               "livestream", "video", "Facebook", "YouTube", "TikTok", "Zalo", "Shopee", "Google Drive", "Google Sheets",
               "API", "server", "database", "token", "prompt", "workflow", "agent", "chatbot", "dashboard", "update",
               "feedback", "meeting", "deadline", "sale page", "file PDF", "link", "backup"]
OWNER_WORDS_MAX, WORD_CHARS_MAX = 75, 40
HINT_CHARS_MAX = 600
RULES_CHARS_MAX = 32000
WINDOW_MAX = 5
CALLED_MIN = .88  # when the name is being called, or carries "OS"
# Elsewhere: (weight of the name up to, likeness needed).
SURE_MIN = ((3.5, .95), (5, CALLED_MIN), (float("inf"), .84))
FOREIGN_WORD_MIN = .93  # one unmarked word is more likely a real English word

_LEAD = re.compile(r"\s*\[(?:FILE ĐANG MỞ trong trình sửa của Naota:|NGỮ CẢNH GIAO DIỆN:)[^\]]*\]\s*")
_TOKEN = re.compile(r"(?:[^\W_][\u0300-\u036f]*)+")
_SENTENCE_END = re.compile(r"[.!?…\n]")
_GAP = re.compile(r"[ \t\u00a0]+|-")


def _keys(words):
    return frozenset(spelling_key(w) for w in words.split())


GREETINGS = _keys("ơi ê này chào ơn hey hello hi alo lô thanks")
_CALL_AFTER = _keys("ơi oi à")
_PEOPLE = _keys("anh chị em bác cô chú ông bà thầy bạn cậu bé cháu dì mợ thím dượng thằng con sếp tên nhà là má mẹ bố ba "
                "mr mrs ms")
_TOWARDS = _keys("cho với của gặp cùng nhắn gọi hỏi bảo nhờ rủ đón thăm kêu for with from to meet of named name")
# Never inside a name: they stand next to it when somebody is called or spoken of.
_WALLS = _keys("ơi ê này chào ơn hey hello hi alo à ạ cho với của gặp anh chị em tên là bác ông bà "
              "và mà thì nhưng hoặc để những các a the of and to is "
              "webp png jpg jpeg gif svg pdf docx xlsx csv zip")
_KNOWN_PLAIN = frozenset(map(spelling_key, VI_PLAIN | EN_GLUE))
_LOANWORDS = _keys(" ".join(HINT_EXTRAS) + """
web app mail chat blog post page site link click menu tab file folder data code test bug fix log admin user online
offline order ship sale shop group fan team check list form note game show live stream review view like share comment""")
# Everyday words that still count as a mishearing when the assistant is being called.
_HEARD_FOR_NAO = _keys("lau lao nau nâu lâu")
_EVERYDAY = _LOANWORDS | _keys("""
ta tao tôi mình nó họ chúng nhà nào này nay nọ kia đó đấy đây đâu gì ai sao thế vậy nhé nha nhỉ à ạ ừ ờ dạ vâng ơi hả
hở là thì mà và với của cho để ở trong ngoài trên dưới từ đến tới lên xuống ra vào về qua lại đi đứng ngồi nằm chạy
bay nhảy có được bị làm ăn uống ngủ chơi học dạy nói nghe nhìn thấy xem tìm hỏi trả lời gọi nhắn viết vẽ cắt dán in
tải chép soạn hôm mai sáng trưa chiều tối đêm ngày tháng tuần giờ phút giây lúc khi hồi buổi mùa xuân hạ thu đông tết
lễ rất quá lắm hơi khá nhiều ít hơn nhất cả mọi mỗi từng các những cái con chiếc bài cuốn quyển tấm bức lá cây hoa quả
trái đã đang sẽ vừa mới còn vẫn cũng đều luôn thường hay cứ rồi nữa thôi ngay liền sớm muộn lâu mau nhanh chậm to nhỏ
lớn bé cao thấp dài ngắn rộng hẹp dày mỏng nặng nhẹ đẹp xấu tốt tệ mạnh yếu nóng lạnh ấm mát khô ướt sạch bẩn đỏ xanh
vàng trắng đen nâu tím hồng xám cam màu sắc hình ảnh chữ số tên tuổi nghề việc chuyện câu tiếng giọng anh chị em cô dì
chú bác ông bà cha mẹ bố má cháu vợ chồng bạn bè thầy trò khách chủ người dân trẻ già cơm nước trà phở bún bánh thịt
cá rau trứng sữa đường muối dầu mắm tiêu ớt tỏi hành gạo mì kẹo kem bia rượu bàn ghế giường tủ cửa sổ phòng bếp sân
vườn ngõ phố xe tàu thuyền máy đèn quạt điện nồi chảo bát đũa thìa dao kéo đầu tóc mặt mắt mũi miệng tai cổ vai tay
chân bụng lưng da tim gan máu não xương trời đất mưa nắng gió bão mây sông núi biển rừng đồng ruộng làng xã huyện tỉnh
thành quê tiền giá lương lãi vốn lỗ hàng đơn kho lô món gói hộp thùng túi giấy bút sách vở báo thư tin nhạc phim đưa
lấy mang cầm giữ bỏ đổ rót đun nấu rửa lau quét giặt phơi treo dọn xếp dựng xây sơn đào lấp cuốc cày trồng tưới hái
nghĩ biết hiểu nhớ quên yêu ghét thích muốn cần phải nên chịu sợ lo buồn vui giận khóc cười đau ốm mệt khoẻ khỏe giúp
đỡ chờ đợi gặp đón tiễn mời rủ nhờ bảo kêu la hét khen chê trách phạt thưởng tặng biếu cúng thử kiểm tra chọn xin cảm
ơn lỗi chào mừng chúc phúc an yên lành kỹ đúng sai thật giả rõ ràng mờ kín đầy vơi hết đôi cặp nhóm đội tổ lớp trường
công ty sở ban hội khoa viện bệnh thuốc sĩ y tá khám chữa tích tắc tí lát chốc tạo sô cua sa bao ngại bởi vì nếu nhưng
hoặc cùng theo như bằng tại do cảnh canh cành cánh tranh thanh danh gánh tránh sánh vành ngành rành mảnh hãng hạng
dạng dáng hàm hầm hâm tham thảm thấm mềm giảm phẩm sản kênh quảng cáo bảng mẫu mã kiểu loại nguồn nhập xuất đổi thay
chỉnh lắp ráp vận chuyển giao nhận kiện vỡ hỏng sót thiếu dư đủ tồn hạn hẹn lịch họp luận kể kế hoạch mục kết doanh
chi phí nợ khoản ngân thẻ quỹ thuế hoá hóa phiếu bản hợp ký sức lực trí tuệ tinh thần giác xúc động tập luyện chăm cố
gắng thất bại thắng thua hoà hòa bình tĩnh quan trọng tâm lý lẽ lòng tưởng nghi ngờ lạ quen cũ gọn gàng vắng ồn tỏ tăm
bên cạnh giữa quanh gần xa cuối giáp trơn tru mượt nhám gai góc vuông tròn dẹt phẳng nghiêng tả cách quyết đích cuộc
bộ dữ liệu coi phép mức cơ đề bất truy dùng tốn lượt ranh giới vị lần định địa nghiệm màn bắt buộc tự đo dòng trùng
phạm mặc khoảng chu kỳ trống đăng chối chỗ nêu cỡ kẹt sống lệnh dẫn tuyệt đối lẫn hệ ẩn liên tính chính im đuôi viên
trạng thái tiên nút dẹp khép thảy dù tạm xảy dính hoạt mốc vòng hiện trang hệt tục ngập dồn dập mất kèm thứ ổn thừa
hẳn rời chết xử khởi tiếp đáng gắn lợi ích mong chứng chạm đếm gồm sinh khắc chừng dấu vết bấm bước ca nội việt khoá
khóa luồng thời gian nhân biến ngược dịch xét trễ chặn giục sự ví dụ thuộc thân tuỳ tùy tiết chấm chế độ tiến thực cột
chụp nhật nghĩa duy chuỗi rỗng nâng cấp dựa sử phình mãi trỏ tượng cất sẵn lệ trượt thoát quyền tác tách kịp ném đời
thúc thẳng thể thống rẽ nhánh ngôn ngữ đụng nền thuật chuẩn cộng nạp gây trần vượt giải mạng đồ đánh dễ nhắc gợi chia
khối nhầm bối chen ná ngớ ngẩn luật thoại đoạn điều mấy khai cài thiểu ngăn phẩy ấy mồi chục nguyên lệch chắc chắn
nuốt lây âm cụm phủ gộp ghép tình phía ngoặc thông khỏi toàn dặn đoán lặp xưng hô hiệu nơi diện quy kép suy vặn chừa
lùi cầu sang đắt cụ thuần soát mẩu tức trở đảo vế đức chứa xúi ngang dở phiên hồ vệ tương nhãn tài khung dọc nhiêu lối
rào thả dò sàng nghỉ hữu đem ngắt nốt hoàn điểm đính gạch đè nhúng truyền khó nghị nổi thương lách hỗ lộ cụt năng môi
cổng ép sâu tất cập chuyên hộ đại tổng gõ lan nhọn trị tệp gỡ hưởng khôi phục phụ cứng khúc chứ tốc ngưỡng nhu cấm
liệt soi lựa cân độc trọn vé đợt thô rẻ cấu phân chèn áp làn rơi đĩa ước lượng đệm hiếm đạt cục đòi lỡ khoan vi vá may
khâu thêu ủi gấp căng chùng siết nới buông đẩy nhấn ấn nhả níu kẹp dắt dìu bế cõng vác khiêng chở thồ thuê mướn vay
trọ ghé tạt quẹo lượn quay xoay lăn ngã té dậy thức tắm gội chải cạo cởi đói no khát say mê ngốc khôn dại ngoan hư
hiền ác thiện giàu nghèo hèn sướng khổ rủi lười siêng nhác vội chua cay ngọt mặn đắng chát bùi béo gầy mập lùn thon
trịa méo xệ nhăn lỳ sần sùi tuột nhớt dẻo giòn cháy khét sét sấm chớp lũ lụt sương tuyết băng khói lửa than củi tro
bụi cát sỏi bùn ao suối mương đê cống bến cảng chó mèo gà vịt lợn heo bò trâu ngựa dê cừu thỏ chuột khỉ voi hổ gấu
chim cú ong bướm kiến muỗi ruồi rắn rùa ếch tôm mực lúa ngô khoai sắn đậu lạc vừng mía chè quýt bưởi chanh dừa xoài
mít ổi nho táo lê mận chuối dứa dưa bí mướp cà rốt hẹ tháp chùa đền miếu thờ lăng cung chợ quán tiệm sạp kệ bày bán lẻ
sỉ buôn chốt mối cọc ứng trước thối quận phường ấp thôn xóm hẻm ngách tư vỉa hè trụ tầng lầu mái vách móng thang then
mũ nón áo quần váy giày dép khăn vạt nhẫn dây chuyền bông kính balo vali gậy chổi giẻ xô chậu hát múa đàn sáo kèn
tuồng chèo kịch diễn lồng phát sóng đài tivi loa mic đấu vô địch cúp huy chương đá bóng đập lông bơi lội đua leo trèo
hoi bèn đành đâm nỗi niềm vả van nài ngỏ ý giãi thổ giấu giếm che đậy lừa dối gạt phỉnh nịnh trêu chọc giỗ cưới tang
 bái rằm mùng đản giáng kỷ niệm quà mứt chưng tét pháo lì xì thọ lạm thoái tăng trưởng phần suất tỷ ngoại hối khẩu
toán vợt rớt rụng rách nứt mẻ sứt gãy bong tróc xước trầy móp han gỉ rữa ôi thiu hôi thơm tanh nồng đáp cứu trợ lập
trình thiết nối chung riêng khác giống nhau trai gái nam nữ ba phê tô tờ thơ cờ vua gỗ gốc cốc rốn trốn lặng tầm tận
gửi gắm a the this that these those it its is are was were be been am does did have has had will would can could
should i you he she we they me him her us them my your his our their at by for from of with and or but so if as about
into over under up down out now today tomorrow morning night day week month year time new old good bad big small
please thanks thank hello hi hey yes ok okay what when where who why how which here there all some any more most very
make made get got give take put see look watch find call ask tell said show help work need want like know think note
not code codes index cloud clouds class clause group grow rock open router page post link file photo video caravan
telegraph germany support shop shopping team meeting supplier customer order sale sales price report
""")
# Two words that are one: a name never takes only half of it. 'can va chạm' is not 'Canva chạm'.
_COMPOUNDS = {tuple(map(spelling_key, pair.split())) for pair in (
    "va chạm", "va đập", "va quệt", "va vấp", "xung quanh", "xung đột", "xung phong")}
# Everyday syllables that together mean nothing, except as the way a name is written down:
# heard -> (name, words that must stand before or None, never before, never after).
_NOT_TIKTOK = (_keys("phân diện thể thành dung tàn di cổ súc chiến"), _keys("độ lực hành ký chiến biến kế"))
_HEARD_PLAIN = {tuple(map(spelling_key, heard.split())): rule for heard, rule in {
    "tích tóc": ("tiktok", None, *_NOT_TIKTOK),
    "tích tốc": ("tiktok", None, *_NOT_TIKTOK),
    # 'da' is leather and 'lô' a batch, so here something must also say that an app is meant.
    "da lô": ("zalo", _keys("mở vào qua lên trên bằng dùng nhắn gửi gọi chat nhóm group app link nick kết nối tài khoản "
                            "đăng cài tải bạn tin số mã inbox ib"), frozenset(), _keys("hội nhô hàng đất vải")),
}.items()}


# -- the lists

def clean_owner_words(value):
    """The owner's own words out of one line of text: tidy, no doubles, in order. All of them."""
    if isinstance(value, (list, tuple)):
        value = ",".join(v for v in value if isinstance(v, str))
    if not isinstance(value, str):
        return []
    kept, seen = [], {ASSISTANT.casefold()}
    for word in re.split(r"[,;\n\r]", unicodedata.normalize("NFC", value)):
        word = " ".join(word.split())
        if word and len(word) <= WORD_CHARS_MAX and word.casefold() not in seen:
            seen.add(word.casefold())
            kept.append(word)
    return kept


def clean_owner_line(value):
    """What the Settings page stores for that box."""
    return ", ".join(clean_owner_words(value))


def built_in_words():
    """What is always listened for, before the owner adds anything."""
    return [ASSISTANT]


def rule_words(settings):
    """Names for fix_names(), most wanted first. settings: the app's settings as a dict, however incomplete."""
    voice = settings.get("voice") if isinstance(settings, dict) else None
    owner = clean_owner_words(voice.get("hotwords") if isinstance(voice, dict) else "")[:OWNER_WORDS_MAX]
    return _unique(built_in_words() + owner + PRODUCTS)


def hint_words(settings, connections=()):
    """Names for the listener's hint and the rewriting prompt: connection names join here, never in the rules."""
    return _unique(rule_words(settings) + clean_owner_words(list(connections or ())))


def _unique(words):
    first = {}
    for word in words:
        first.setdefault(word.casefold(), word)
    return list(first.values())


def hint_text(words):
    """Names for the listening machine, the most wanted last because it only heeds the end."""
    chosen, room = [], HINT_CHARS_MAX
    for word in _unique(list(words) + HINT_EXTRAS) if words else []:
        if len(word) + 2 > room:
            break
        chosen.append(word)
        room -= len(word) + 2
    return ", ".join(reversed(chosen))


def split_lead(text):
    """(blocks the web page put in front, the words spoken); joined they give the text back exactly."""
    at = 0
    while match := _LEAD.match(text, at):
        at = match.end()
    return text[:at], text[at:]


# -- the repair

class _Name:
    """A listed name, ready to compare."""

    def __init__(self, term):
        self.term = term
        self.joined = "".join(_TOKEN.findall(unicodedata.normalize("NFC", term))).casefold()
        self.key = spelling_key(" ".join(_TOKEN.findall(term)))
        self.is_assistant = term.casefold() == ASSISTANT.casefold()
        self.forms = [] if too_short(term) else [_Form(self, form) for form in spoken_forms(term)]


class _Form:
    def __init__(self, name, sound):
        self.name, self.sound, self.weight = name, sound, weight(sound)
        self.need = CALLED_MIN if name.is_assistant else next(m for most, m in SURE_MIN if self.weight <= most)


@lru_cache()
def _prepared(terms):
    """(forms by the first sound heard, names by spelling without spaces, keys of names written right)."""
    names = [_Name(t) for t in terms]
    forms = [form for name in names for form in name.forms]
    by_onset = {c: [f for f in forms if onset_gap(f.sound, c) <= SOUND_SLIP] for c in "abcdefghiklmnoprstuvCN"}
    return by_onset, {n.joined: n for n in reversed(names)}, {n.key for n in names}


# Tones and letters. A foreign name is written down in level or rising syllables; ? and ~ never appear, and
# a falling or heavy one only on a swallowed syllable ('gờ', 'pừn') or in a name that is Vietnamese itself.
_NEVER_IN_NAMES = re.compile("[\u0303\u0309]")
_LOW_TONES = re.compile("\u0323|^[^ơưâ]*\u0300")  # a spelling key keeps its tones at the end
_FALLING = re.compile("\u0300")
_ONLY_VIETNAMESE = re.compile("[đăơư\u0309\u0323]|[âêô][\u0300\u0301\u0303]")


class _Word:
    def __init__(self, match, frozen):
        self.start, self.end = match.span()
        self.text = unicodedata.normalize("NFC", match.group())
        self.key = spelling_key(self.text)
        self.capital = self.text[0].isupper()
        self.wall = self.key in _WALLS
        self.protected = is_protected(self.text)
        self.frozen = frozen or self.wall or self.protected
        self.everyday = self.maybe_everyday = self.key in _EVERYDAY
        self.is_name = False
        self.low = bool(_LOW_TONES.search(self.key))
        # 'cần' is a real word; of the falling ones only 'cờ', 'giờ' also spell a lone foreign consonant.
        self.no_name = bool(_NEVER_IN_NAMES.search(self.key)
                            or (self.everyday and _FALLING.search(self.key) and "ơ" not in self.key))

    def is_strange(self):
        """Neither a Vietnamese syllable, nor English known here, nor a name, nor a number."""
        return not (self.frozen or self.everyday or self.key in _KNOWN_PLAIN or self.key in _LOANWORDS
                    or any(c.isdigit() for c in self.key) or is_syllable(strip_marks(self.text.casefold())))


def fix_names(text, words):
    """The same text with misheard names put right. Untouched text comes back exactly as given."""
    if not isinstance(text, str):
        return "" if text is None else str(text)
    if len(text) > RULES_CHARS_MAX or not words:
        return text
    lead, speech = split_lead(text)
    names = _prepared(tuple(w for w in words if isinstance(w, str) and w.strip()))
    # A repair changes its neighbours' surroundings: go on until nothing moves, so a second call finds nothing.
    # It ends, because a name put right is never touched again.
    known = {}  # distances already worked out: the second look mostly meets the same words
    while (fixed := _pass(speech, *names, known)) != speech:
        speech = fixed
    return lead + speech


def _pass(text, by_onset, by_spelling, right_keys, known):
    spans = verbatim_spans(text)
    words = [_Word(m, any(a < m.end() and m.start() < b for a, b in spans)) for m in _TOKEN.finditer(text)]
    linked = [bool(_GAP.fullmatch(text[a.end:b.start])) for a, b in zip(words, words[1:])] + [False]
    if words and all(w.text.isascii() for w in words):  # typed or heard without marks: 'nao ta' may be 'nào ta'
        for w in words:
            w.maybe_everyday = w.everyday or w.key in _bare_everyday()
    _keep_right_names(words, linked, right_keys)
    _mark_languages(text, words)
    found, called = [], set()
    for again in (False, True):
        for i in range(len(words)):
            for size in range(1, WINDOW_MAX + 1):
                if i + size > len(words) or (size > 1 and not linked[i + size - 2]):
                    break
                hit = _judge(words, linked, i, size, by_onset, by_spelling, called, known)
                if hit:
                    found.append((*hit, i))
        if not again:
            called = {tuple(w.key for w in words[i:i + n]) for _, term, n, i in found if term == ASSISTANT}
            if not called:
                break
    out, taken = [], set()
    for _, term, size, i in sorted(found, key=lambda f: (-f[0], f[2], f[3])):
        if taken.isdisjoint(range(i, i + size)):
            taken.update(range(i, i + size))
            out.append((words[i].start, words[i + size - 1].end, term))
    for start, end, term in sorted(out, reverse=True):
        text = text[:start] + term + text[end:]
    return text


@lru_cache()
def _bare_everyday():
    return frozenset(strip_marks(k) for k in _EVERYDAY)


def _keep_right_names(words, linked, right_keys):
    """A name already written right is not touched, whatever its case, nor used to build another."""
    for i in range(len(words)):
        key = ""
        for size in range(1, WINDOW_MAX + 1):
            if i + size > len(words) or (size > 1 and not linked[i + size - 2]):
                break
            key = spelling_key(" ".join(w.text for w in words[i:i + size]))
            if key in right_keys:
                for w in words[i:i + size]:
                    w.frozen = w.is_name = True


def _mark_languages(text, words):
    """For each word: how many words of its sentence can only be some third language, net of the known ones.

    The names were built for Vietnamese and English speech; 'uma loja de' is not a mishearing of Lazada.
    """
    at = 0
    while at < len(words):
        end = at + 1
        while end < len(words) and not _SENTENCE_END.search(text, words[end - 1].end, words[end].start):
            end += 1
        sentence = words[at:end]
        strange = [w.is_strange() for w in sentence]
        known = float("inf") if any(_ONLY_VIETNAMESE.search(w.key) for w in sentence) else sum(
            w.key in _KNOWN_PLAIN for w in sentence)
        for word, odd in zip(sentence, strange):
            word.strange, word.excess = odd, sum(strange) - known
        at = end


def _judge(words, linked, i, size, by_onset, by_spelling, called, known):
    """(likeness, name, how many words it replaces) when words[i:i+size] is that name, else None."""
    window = words[i:i + size]
    before = words[i - 1] if i and linked[i - 1] else None
    after = words[i + size] if linked[i + size - 1] else None
    if after and (window[-1].key, after.key) in _COMPOUNDS:
        return None
    joined = "".join(w.text for w in window).casefold()
    same = by_spelling.get(joined)
    if size > 1 and same and not same.is_assistant and not any(
            w.wall or (w.protected and w.key != "open") for w in window):
        return 1.0, same.term, size  # 'open router': only the space is wrong
    if any(w.frozen for w in window):
        return None
    plain_name = _heard_plain(window, before, after, by_spelling)
    if plain_name:
        return 1.0, plain_name, size
    follows = i + size
    called_after = after and after.key in _CALL_AFTER
    has_os = _os_length(words, linked, follows)
    is_called = has_os or called_after or _greeted(words, i)
    plain = all(w.everyday if is_called else w.maybe_everyday for w in window)
    if plain and not (has_os or (is_called and any(w.key in _HEARD_FOR_NAO for w in window))
                      or tuple(w.key for w in window) in called):
        return None
    strict = not (is_called or tuple(w.key for w in window) in called)
    not_speech = any(w.no_name for w in window) or window[0].excess > sum(w.strange for w in window)
    if strict and not_speech:
        return None
    heard = sounds(joined if size == 1 else " ".join(w.text for w in window))
    if not heard:
        return None
    heard_weight, best = weight(heard), None
    # Vietnamese is written down syllable by syllable; one longer word, marked or not, is likely foreign.
    foreign = size == 1 and (window[0].text.isascii() or not is_syllable(strip_marks(joined)))
    exact = any(w.low for w in window)
    for form in by_onset.get(heard[0], ()):
        need = form.need
        if form.name.is_assistant:
            need = SURE_MIN[0][1] if strict else need
        if not form.name.is_assistant and (not_speech or (exact and heard != form.sound)):
            continue
        if foreign and not form.name.is_assistant:
            need = max(need, FOREIGN_WORD_MIN)
        most = max(form.weight, heard_weight)
        room = (1 - need) * most + 1e-9
        if abs(form.weight - heard_weight) > room / SOUND_LOOSE:
            continue  # a unit of weight is never lost for less
        key = heard, form.sound, room
        if key not in known:
            known[key] = distance(*key)
        score = 1 - known[key] / most
        if score >= need - 1e-9 and (best is None or score > best[0]):
            best = (score, form.name)
    if best is None:
        return None
    score, name = best
    if name.is_assistant and has_os:
        return score + 1, ASSISTANT.upper(), size + has_os
    if _is_someone(words, linked, i, size, before, name.is_assistant):
        return None
    return score, name.term, size


def _heard_plain(window, before, after, by_spelling):
    """The listed name these everyday syllables stand for, or None."""
    rule = _HEARD_PLAIN.get(tuple(w.key for w in window))
    if not rule or rule[0] not in by_spelling:
        return None
    joined, wanted, not_before, not_after = rule
    first, last = before.key if before else "", after.key if after else ""
    if first in not_before or last in not_after or (wanted is not None and first not in wanted):
        return None
    return by_spelling[joined].term


def _os_length(words, linked, at):
    """How many words from `at` on spell the tail "OS", as in 'Nô ta OS'."""
    keys = []
    while len(keys) < _OS_LONGEST and linked[at - 1]:
        keys.append(words[at].key)
        at += 1
    return next((len(tail) for tail in _OS_TAILS if keys[:len(tail)] == tail), 0)


_OS_TAILS = [[spelling_key(w) for w in tail.split()] for tail in ("ô ét ét", "ô ét", "o s", "os")]
_OS_LONGEST = max(map(len, _OS_TAILS))


def _greeted(words, i):
    """'chào ...', 'ê ...', 'cảm ơn, ...', 'thank you ...' right before word i."""
    if i and words[i - 1].key in GREETINGS - _CALL_AFTER:
        return True
    return i > 1 and [w.key for w in words[i - 2:i]] == ["thank", "you"]


def _is_someone(words, linked, i, size, before, is_assistant):
    """Do the words around say that this is a person, not the listed name?"""
    after = words[i + size] if linked[i + size - 1] else None
    capital = words[i].capital
    if after and after.capital and (capital or is_assistant) and not after.is_name and after.key not in _CALL_AFTER:
        return True  # 'Na Ta Linh': a longer personal name
    if before is None:
        return False
    if before.key in _PEOPLE and (is_assistant or capital):
        return True
    if before.key in _TOWARDS and (is_assistant or (capital and size > 1)):
        return True
    return is_assistant and capital and before.capital and i > 1 and linked[i - 2] and before.key not in GREETINGS
