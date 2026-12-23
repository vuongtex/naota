"""The rule level: sounds, lists, and the instant repair of misheard names. Codes are the requirement's."""
import random
import subprocess
import sys
import time
import unicodedata

from _case_runner import SERVER, case, run_cases
from speech_sounds import is_protected, similarity, spelling_key, strip_marks, too_short, verbatim_pieces
import speech_words
from speech_words import (HINT_EXTRAS, PRODUCTS, _prepared, built_in_words, clean_owner_line, clean_owner_words, fix_names,
                          hint_text, hint_words, rule_words, split_lead)

OWNER = {"voice": {"hotwords": "Sapo, Haravan, Facebook, TikTok, Shopee, landing page, Vina Trà"}}
WORDS = rule_words(OWNER)


def same(*texts, words=WORDS):
    for text in texts:
        assert fix_names(text, words) == text, (text, fix_names(text, words))


def becomes(pairs, words=WORDS):
    for text, want in pairs.items():
        got = fix_names(text, words)
        assert got == want, (text, got)
        assert fix_names(got, words) == got, ("not settled", got)


# -- sounds

@case("6 likeness: the imposed marks, symmetry, empty")
def likeness():
    for a, b in (("phây búc", "Facebook"), ("ti tóc", "TikTok"), ("tê lê gam", "Telegram"), ("sô pi", "Shopee")):
        assert similarity(a, b) >= .75, (a, similarity(a, b))
    for a, b in (("giao hàng", "trả hàng"), ("lịch hẹn", "Telegram"), ("kho hàng", "Sapo"), ("mua", "Zalo")):
        assert similarity(a, b) < .6, (a, similarity(a, b))
    for a, b in (("Nao tà", "Naota"), ("dì", "gì"), ("sao", "xao"), ("Sapo", "SAPO")):
        assert similarity(a, b) == 1, (a, b)
    assert similarity("", "Zalo") == similarity("Zalo", None) == similarity("...", "Zalo") == 0
    names = PRODUCTS + ["phây búc", "giao hàng", "Lau ta", "mua"]
    for a in names:
        for b in names:
            assert 0 <= similarity(a, b) <= 1 and abs(similarity(a, b) - similarity(b, a)) <= .05


@case("6 marks, short words, protected words, verbatim pieces")
def small_tools():
    assert strip_marks("Đặt hàng Xoá") == strip_marks(unicodedata.normalize("NFD", "Đặt hàng Xoá")) == "Dat hang Xoa"
    assert too_short("ta") and too_short("") and too_short("mua") and not too_short("Zalo") and not too_short("Grok")
    for word in ("không chẳng chưa đừng chớ bật tắt mở đóng dừng xoá xóa huỷ hủy gửi chuyển đặt mua bán đọc ghi lưu sửa xong "
                 "thêm bớt tăng giảm chỉ trừ trước sau một mười nghìn triệu tỷ KHÔNG khong not don't delete send ten "
                 "million stop buy sell before after " + unicodedata.normalize("NFD", "đừng")).split():
        assert is_protected(word), word
    assert not any(map(is_protected, ("Naota", "đơn", "khách", "phây", "")))
    text = "mở https://nota.vn/bai, gửi a.b@x.com file bao-cao.xlsx ở D:/kho/x.txt và ~/a/b rồi nota.vn."
    assert verbatim_pieces(text) == ["https://nota.vn/bai", "a.b@x.com", "bao-cao.xlsx", "D:/kho/x.txt", "~/a/b", "nota.vn"]


@case("B1 a file name may carry Vietnamese letters")
def vietnamese_files():
    for text, name in (("mở file Naôta.txt", "Naôta.txt"), ("gửi báo-cáo-Nô-ta.xlsx", "báo-cáo-Nô-ta.xlsx"),
                       ("xem kho/Nô ta/sa-pô.md ngay", "ta/sa-pô.md"), ("файл-nota.docx", "файл-nota.docx")):
        for form in ("NFC", "NFD"):
            said = unicodedata.normalize(form, text)
            assert any(p.endswith(unicodedata.normalize(form, name)) for p in verbatim_pieces(said)), (form, said)
            same(said)
    becomes({"mở file Naôta.txt trong sa pô.": "mở file Naôta.txt trong Sapo."})


@case("B2 a long phrase survives a wrong or missing first consonant; two syllables do not")
def long_phrases():
    for a, b in (("cai cờ rô sóp tim", "Microsoft Teams"), ("ai cờ rô sóp tim", "Microsoft Teams"), ("đan va cô đi", "Canva Code")):
        assert similarity(a, b) >= .6 and similarity(b, a) >= .6, (a, similarity(a, b))
    for a, b in (("báo cáo doanh thu", "Microsoft Teams"), ("lịch họp chiều nay", "Google Sheets"), ("giao hàng", "trả hàng")):
        assert similarity(a, b) < .6, (a, similarity(a, b))


@case("B3 a hard g in Git and Get; Gemini stays soft")
def hard_g():
    for a, b in (("ghít láp", "GitLab"), ("khít hắp", "GitHub"), ("ghét pót", "GetPos"), ("gít háp", "GitHub"), ("giê mi nai", "Gemini")):
        assert similarity(a, b) >= .75, (a, similarity(a, b))
    assert similarity("giê mi ni", "Gemini") == 1 > similarity("ghê mi ni", "Gemini")


@case("B4 one short word is not a longer name cut short")
def cut_short():
    for a, b in (("cành", "Canva"), ("hạt", "Haravan"), ("sạp", "Sapo ERP"), ("nốt", "Notion"), ("cam", "Canva"), ("tê", "Telegram")):
        assert similarity(a, b) < .6 and similarity(b, a) < .6, (a, similarity(a, b))
    assert similarity("gờ rốc", "Grok") == 1


SHOP = rule_words({"voice": {"hotwords": "Canva, Pancake, Webcake, Sapo, Haravan, Shopee, Zalo, KiotViet, Lazada, Misa, "
                                         "Notion, Trello"}})


@case("B5 plain Vietnamese and other languages stay; what was repaired still is")
def false_alarms():
    same("Việc đã lỡ lưu một tên", "Trang web khác không đọc được", "một phiên web khác đang giữ kết nối",
         "mã không có hay đã đăng nhập", "Gõ tên tài khoản vào ô tên đăng nhập", "nhãn cột việc, thư mục",
         "Câu tự viết mà làm", "chủ đề mình trả lời được", "khoan vào lại tài khoản", "nha đã thả phần ngữ cảnh",
         "seu próprio domínio", "uma loja de conexões", "nada de comandos", "biaya per hari dan per penyedia", words=SHOP)
    same("quyết viết cho xong", "nói sang chuyện khác", "cắt vết bẩn đi", "lộ ra đã lỡ", "hai mẫu cần vá", "tổ đã dạt",
         "la tienda no abre hoy, nada de pedidos", "per hari penjualan toko", words=SHOP)
    becomes({"mở can va thiết kế": "mở Canva thiết kế", "vào ha ra van xem đơn": "vào Haravan xem đơn",
             "ki ốt việt báo lỗi": "KiotViet báo lỗi", "la da đa có đơn mới": "Lazada có đơn mới", "mi sa lỗi": "Misa lỗi",
             "pan kếch với web kếch": "Pancake với Webcake", "mở tre lô": "mở Trello", "mở Telegam": "mở Telegram",
             "please check sa po orders": "please check Sapo orders", "deploy landing page lên server sa pô":
             "deploy landing page lên server Sapo", "hỏi cờ lao đờ": "hỏi Claude"}, words=SHOP)


@case("B5 the cause: no two everyday words side by side may make a name, whatever the names")
def everyday_pairs():
    plain = sorted(k for k in speech_words._EVERYDAY if len(k) > 1)
    rnd = random.Random(5)
    for _ in range(20000):
        pair = unicodedata.normalize("NFC", " ".join(rnd.choice(plain) for _ in range(2)))
        listed = pair.replace(" ", "") in ("openai", "openrouter") or tuple(map(spelling_key, pair.split())) in speech_words._HEARD_PLAIN
        assert fix_names(pair, SHOP) == pair or listed, pair


SELLER = rule_words({"voice": {"hotwords": "Canva, Pancake, Webcake, Sapo, Haravan, Shopee, Zalo, KiotViet, Lazada, "
                                           "Misa, Notion, Trello, Facebook, TikTok"}})


@case("loi-noi 2 what must stay as it was said")
def second_round_stays():
    same("anh thấy cần va chạm ít thôi", "cần va chạm nhẹ", "lọc tiếng nói xung quanh", "png, jpg hoặc webp khác xem",
         "em cần và anh cũng cần", "mở can và thiết kế", "mở ra lô hàng mới", "việc đã lỡ lưu", "trang web khác",
         "hay đã đăng nhập", "domínio", "xe can va chạm nhẹ", words=SELLER)
    # The heard forms of TikTok and Zalo, where they are part of something else.
    same("tích tắc", "chờ tích tắc là xong", "phân tích tốc độ trang web", "diện tích tóc", "thành tích tốc ký",
         "mở da lô hàng mới", "bôi lên da lô hội", "ghế da lô mới", "da lô này đẹp", "mở da", "face id", words=SELLER)
    # Only a listed name may be written in.
    same("mở da lô", "tích tóc", "tích tốc", words=rule_words({}))


@case("loi-noi 2 what must be put right")
def second_round_repairs():
    becomes({"mở da lô": "mở Zalo", "đăng lên face búc": "đăng lên Facebook", "tích tóc": "TikTok", "tích tốc": "TikTok",
             "mở can va": "mở Canva", "vào can va làm ảnh": "vào Canva làm ảnh", "đăng lên phây búc": "đăng lên Facebook",
             "ti tóc": "TikTok", "ha ra van": "Haravan", "kiốt việt": "KiotViet", "la da đa": "Lazada",
             "web kếch": "Webcake", "gờ rốc": "Grok", "chắc gpt": "ChatGPT",
             "nhắn khách qua da lô nhé": "nhắn khách qua Zalo nhé", "phân tích tích tóc": "phân tích TikTok",
             "đăng face búc, tích tóc và da lô": "đăng Facebook, TikTok và da lô",
             "của kênh Tích tốc": "của kênh TikTok"}, words=SELLER)
    loose = unicodedata.normalize("NFD", "đăng tích tóc")
    assert fix_names(loose, SELLER) == unicodedata.normalize("NFD", "đăng ") + "TikTok"


# -- lists

@case("L1 L2 the lists, whatever state the settings are in")
def lists():
    for settings in ({}, None, {"voice": None}, {"voice": {}}, {"voice": {"hotwords": None}}, {"voice": {"hotwords": 5}},
                     {"voice": {"hotwords": " ,; \n"}}, {"voice": "x"}):
        assert rule_words(settings) == ["Naota"] + PRODUCTS, settings
    line = " Vina  Trà ; sapo,\nSAPO, naota, " + "x" * 41 + ", " + "y" * 40 + ",claude"
    assert clean_owner_words(line) == ["Vina Trà", "sapo", "y" * 40, "claude"]
    assert clean_owner_line(line) == "Vina Trà, sapo, " + "y" * 40 + ", claude"
    assert clean_owner_line(clean_owner_line(line)) == clean_owner_line(line) and clean_owner_line(None) == ""
    many = {"voice": {"hotwords": ",".join(f"Tên{i}" for i in range(60))}}
    assert all(f"Tên{i}" in rule_words(many) for i in range(60))
    assert built_in_words() == ["Naota"]
    assert "Canva" in hint_words(OWNER, ["Canva"]) and "Canva" not in rule_words(OWNER)


@case("L3 the hint for the listening machine")
def hint():
    assert hint_text([]) == ""
    short = hint_text(hint_words(OWNER, ["Canva"]))
    assert short.endswith("Naota") and "GitHub Actions" in short and "deploy" in short and "Telegram" in short
    assert short.index("landing page") > short.index("Canva") > short.index("deploy") and "." not in short
    crowded = hint_text(rule_words({"voice": {"hotwords": ",".join(f"Khách hàng số {i:03}" for i in range(24))}}))
    assert len(crowded) <= 600 and crowded.endswith("Naota") and all(f"{i:03}" in crowded for i in range(24))
    assert len(hint_text(["Naota"] + [f"{i}" + "k" * 38 for i in range(60)])) <= 600
    assert len(HINT_EXTRAS) >= 24


# -- repairs

@case("L4 L6 L7 example 1 calling the assistant")
def calling():
    becomes({"Nao tà ơi chiều nay có mấy cuộc hẹn": "Naota ơi chiều nay có mấy cuộc hẹn", "ê Nao tà": "ê Naota",
             "Lau ta ơi": "Naota ơi", "chào Nô ta": "chào Naota", "cảm ơn Na ô ta nhé": "cảm ơn Naota nhé",
             "Cám ơn, Nao-tà": "Cám ơn, Naota", "hello Naoto": "hello Naota", "thank you Nao Ta": "thank you Naota",
             "Lau ta ơi, lau ta xem giúp": "Naota ơi, Naota xem giúp"})


@case("L5 L12 everyday words side by side stay")
def everyday():
    same("Nào ta đi ăn đi", "hôm nay nào ta cùng đi", "đã viết xong rồi", "cả nhà ta ơi", "nhà ta ơi về thôi",
         "nhớ lau tay trước khi ăn", "đi Sa Pa chơi", "mở cloud lên", "chờ tí tách cà phê", "nao ta di an di",
         "please note a meeting with the group", "tổ chức lớp vẽ cho trẻ em")
    same("cần và đủ", "chỉ cần và nên", words=rule_words({}))


@case("L6 L3-2 names in pieces, several places, line breaks and punctuation kept")
def pieces():
    becomes({"mở sa pô xem đơn": "mở Sapo xem đơn", "đăng phây búc, ti tóc và sô pi!": "đăng Facebook, TikTok và Shopee!",
             "sa pô\n\n(sa pô) sa  pô…": "Sapo\n\n(Sapo) Sapo…", "mở open router": "mở OpenRouter", "open ai": "OpenAI",
             "tạo len đinh bết": "tạo landing page", "hỏi chát gi pi ti hay gờ rốc": "hỏi ChatGPT hay Grok",
             "hỏi an ti gra vi ti rồi an tro píc": "hỏi Antigravity rồi Anthropic",
             "nhắn qua tê lê gam, ô la ma, đíp xích": "nhắn qua Telegram, Ollama, DeepSeek"})
    loose = unicodedata.normalize("NFD", "mở phây búc lên")
    assert fix_names(loose, WORDS) == loose.replace(unicodedata.normalize("NFD", "phây búc"), "Facebook")


@case("L8 the tail OS")
def tail_os():
    becomes({"Nô ta OS chạy chưa": "NAOTA chạy chưa", "bản mới của nao tà ô ét ét": "bản mới của NAOTA"})


@case("L9 L10 example 2 somebody else is meant")
def people():
    same("Mang quà sang nhà chị Na Ta", "chiều qua đón bác Nao Tá ở bến xe", "gửi cho Nao Tà", "đi với Nao Tà", "của Nao Tà",
         "gặp Nao Tà", "anh Nao Tà ơi", "nó tên Nao Tà", "Nao Ta Linh gọi", "ông Nguyễn Nao Tà tới")


@case("L11 example 4 protected words are never replaced or swallowed")
def protected():
    names = rule_words({"voice": {"hotwords": "Chuyen Hai, Khongo, Tendo, Dung Huy, Haitrieu, Muaban, Notto"}})
    same("đừng chuyển hai triệu cho họ", "không gõ nữa", "mua bán", "đừng huỷ", "hai triệu", "ten đô", "not to", words=names)


@case("L13 example 5 paths, files, addresses")
def verbatim():
    same("mở https://nota.vn/bai", "xem D:/naoto/nauta.txt", "gửi naoto@nauta.vn", "file nauta.pdf", "vào nauta.vn ơi")


@case("L14 L15 right names, nothing to do, settled after one pass")
def settled():
    same("Naota ơi", "NAOTA ơi", "bản Groq và Grok, grok với groq", "  hai   khoảng\ttrắng \n", "", "Vina Trà", "🙂 ạ")
    same("Groq", words=["Grok", "Groq"])


@case("L16 L3-4 blocks in front of the speech")
def leads():
    file, page = "[FILE ĐANG MỞ trong trình sửa của Naota: kho/Nao tà ơi.md]", "[NGỮ CẢNH GIAO DIỆN: trang sa pô]"
    for lead in ("", file, page, f" {file}\n\n{page}  ", page + file):
        text = lead + "sa pô  "
        assert split_lead(text) == (lead, "sa pô  ") and fix_names(text, WORDS) == lead + "Sapo  "
    assert split_lead("[KHÁC: sa pô] a") == ("", "[KHÁC: sa pô] a")
    assert fix_names("[KHÁC: sa pô] a", WORDS) == "[KHÁC: Sapo] a"
    assert split_lead(page[:-1]) == ("", page[:-1])


@case("L3-1 L3-3 odd input")
def odd_input():
    assert fix_names("sa pô", []) == "sa pô" and fix_names(None, WORDS) == "" and fix_names(12, WORDS) == "12"
    edge = "sa pô" + " " * (32000 - 5)
    assert fix_names(edge, WORDS).startswith("Sapo") and fix_names(edge + " ", WORDS) == edge + " "


@case("L17 speed: 400 words, 90 names")
def speed():
    names = rule_words({"voice": {"hotwords": ",".join(
        a + b for a in "Sa Ha Mi Vi Bi Ka Lo Ti Da Na".split() for b in ("po", "ravan", "nota", "tex", "ngosen", "zalo", "mex", "ko"))}})
    assert len(names) >= 90
    rnd = random.Random(7)
    parts = [a + b + c for a in "b c d đ g h kh l m n nh ph s t th tr v x".split() for b in "a á ô ơ ê i u ay".split()
             for c in ("", "n", "ng", "t")]
    plain = "hôm nay chúng ta họp lúc chín giờ sáng để bàn về đơn hàng mới của khách và giao hàng trong tuần này nhé ".split()
    near = "sa pô mi nô ta ha ra vanh bi tếch ti nô ta ka ngô xen đa lô vi mếch lô za lâu na tơ hà rá ván nố tà".split()
    for words in ((plain * 20)[:400], (near * 20)[:400], [rnd.choice(parts) for _ in range(400)]):
        start = time.perf_counter()
        fix_names(" ".join(words), names)
        assert time.perf_counter() - start < .2
    _prepared.cache_clear()
    for _ in range(2):
        start = time.perf_counter()
        fix_names("mở sa pô xem đơn của chị Hoa", names)
        assert time.perf_counter() - start < .005


@case("7 each file loads alone, says nothing, calls nothing")
def loading():
    import os
    for name in sorted(os.listdir(SERVER)):
        if name.startswith(("speech_", "mandate_", "image_draw", "image_ref", "image_tool", "png_mark", "vault_paths",
                            "chatgpt_gateway", "async_guard", "said_error")) and not name.endswith("_host.py"):
            done = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {SERVER!r}); import {name[:-3]}; "
                                   "assert 'httpx' not in sys.modules"], capture_output=True, text=True)
            assert done.returncode == 0 and not done.stdout and not done.stderr, (name, done.stderr)


if __name__ == "__main__":
    run_cases()
