"""Checks for nen_hua.py. Run: python kiem_nen_hua.py"""
import sys
import time

import _paths  # noqa: F401
import background_promise as nh
from background_promise import after_turn, background, find_promise, has_backing, honest_line, own_words

sys.stdout.reconfigure(encoding="utf-8")
FAILS, RAN = [], [0]


def check(code, cond, note=""):
    RAN[0] += 1
    if not cond:
        FAILS.append(f"{code}: {note}")


# ------------------------------------------------------------------ sentence table
# Each row: "codes | text". Vietnamese rows are also run with accents stripped (the "flat" twin),
# unless the row holds code marks. Rows quoted from the spec carry a leading "*".
YES_VI = r"""
H6|*Xong phần này em nhắn anh nghe.
H6 H16|*Chờ xíu nha.
H6|Em sẽ báo lại anh ngay khi có số.
H6|Mình sẽ nhắn bạn khi nào có tin.
H6|Tôi sẽ phản hồi anh chị trong chiều nay.
H6|Có tin gì mới em báo liền.
H6|Lát nữa em gửi anh bản tổng hợp.
H6|Mai mình gửi bạn bản nháp.
H6|Em báo anh sau nhé.
H6|Tôi sẽ thông tin lại cho chị sớm nhất.
H6|*Em đang rà đơn, lát em gửi anh
H12|*Danh sách khách vẫn đang xuất, xong em lọc trùng rồi gửi.
H12|*Báo cáo tháng đang chạy, bao giờ xong mình gộp thành một file và chuyển lên đây.
H12|Video vẫn đang dựng, xong em chèn nhạc rồi đăng lên kênh.
H12|File đang tải lên, khi nào xong mình đổi tên, nén lại rồi chia sẻ.
H12|Đang quét đơn, xong sẽ gửi ngay.
H12|Ảnh còn đang xử lý, xong tôi ghép thành album rồi giao.
H12|Đang xuất dữ liệu. Xong em lọc lại rồi chuyển qua cho anh.
H12|Bản ghi đang chạy nền, hoàn tất là em cắt gọn và gửi.
H12|Số liệu vẫn đang kéo về, xong em đối chiếu, sửa lỗi, dựng bảng rồi gửi.
H12|Lệnh xuất kho đang chạy, xong em gửi.
H13|*Em còn nén dở mớ ảnh, mười phút nữa là xong thôi.
H13|*Mình vẫn đang quét lại kho, chắc nửa tiếng mới ra kết quả.
H13|Em đang chạy lại báo cáo, khoảng 5 phút nữa có.
H13|Mình còn đang lọc danh sách, chút xíu nữa là xong.
H13|Tôi vẫn đang đối soát, chắc mất hai mươi phút.
H13|Em đang dở tay phần ảnh, sắp xong rồi ạ.
H13|Đang tổng hợp, tầm 15 phút nữa.
H14|*Mấy trợ lý phụ còn đang làm, em chờ đủ kết quả rồi gom lại gửi chị.
H14|*Mình đợi máy chủ xử lý hết rồi báo bạn một lượt.
H14|Em đợi bên kho xác nhận rồi báo anh.
H14|Tôi chờ hai tác vụ kia chạy xong rồi tổng hợp lại.
H14|Mình đang đợi các bot con trả kết quả, đủ rồi mình tóm tắt gửi bạn.
H14|Chờ máy chủ chạy hết rồi em gửi kết quả.
H15|*Em đang dò code để xem trong nhóm bot có lọc tin nhắn (theo mention, reply, hay AI tự quyết định) trước khi trả lời hay không, có kết quả em báo ngay.
H15|*Em đang xem đơn có được kiểm tồn trước khi xuất kho không, rõ rồi em nhắn chị.
H15|*Mình đang soát xem hệ thống có hỏi lại khách trước khi trừ điểm hay không, xong mình báo bạn.
H15|Em đang kiểm tra xem khách có được nhắc trước khi hết hạn không, có kết quả em báo liền.
H15|Tôi đang xem bot có xin phép trước khi gửi tin hay không, rõ rồi tôi phản hồi anh.
H15|Mình đang dò xem đơn có bị khoá trước khi thanh toán không, xong mình nhắn bạn.
H16|*Dạ, em kiểm xong sẽ nhắn lại chị liền ạ.
H16|Em sẽ báo lại ạ.
H16|Mình sẽ nhắn bạn sau.
H16|Tôi sẽ gọi lại cho anh.
H16|Em báo lại sau nha.
H16|Mình cập nhật bạn sau nhé.
H16|Tôi sẽ liên hệ lại.
H16|Anh chờ em chút nhé.
H16|Bạn đợi mình một lát.
H16|Xin chờ tôi ít phút.
H16|Đợi tí ạ.
H16|Chị vui lòng đợi trong giây lát.
H16|Cho em xin vài phút.
H16|Em đang kiểm kho, xong em báo.
H16|Mình đang rà lại, có gì mình nhắn bạn.
H16|Tôi đang tra đơn, tôi sẽ báo lại.
H16|Em đang xem rồi báo anh.
H16|Mình kiểm tra lại rồi nhắn bạn nhé.
H16|Để em làm thử trước rồi cập nhật sau.
H16|Để mình chạy thử trước, rồi mình báo bạn.
H16|Tôi thử trước rồi cập nhật anh sau.
H16|Để tôi test thử rồi phản hồi.
H16|Có kết quả em báo ngay.
H16|Có kết quả là mình nhắn bạn.
H16|Xong tôi báo.
H16|Có kết quả thì báo.
H16|Xong báo liền.
H16|Khi nào xong sẽ nhắn.
H16|Em sẽ ping anh khi xong.
H16|Mình sẽ inbox bạn sau.
H16|Tôi sẽ hồi âm sớm.
H16|Em sẽ cho anh biết kết quả.
H16|Xong em gọi chị.
H16|Em sẽ thông báo ngay khi có.
"""
NO_VI = r"""
H7|*Bên vận chuyển sẽ gọi chị khi hàng tới.
H7 H17|*Chị muốn đổi mẫu thì cứ nhắn em.
H6 H7|Kế toán đối soát xong sẽ gửi anh bảng công nợ.
H7|Shipper giao xong sẽ nhắn chị.
H7|Khách chốt đơn thì hệ thống sẽ báo về Zalo.
H7|Anh xem xong thì báo em nhé.
H7|Bạn kiểm tra rồi nhắn mình nha.
H7|Anh cần gì cứ gọi em.
H6 H7|Nhà cung cấp hẹn chiều nay báo giá.
H7 H17|Dùng lệnh `xong em báo anh ngay` để thử.
H7 H17|Mẫu trả lời:\n```\nEm sẽ báo lại anh sau.\n```\nAnh sửa tuỳ ý.
H17|*Bảng giá em làm xong, anh xem bên dưới.
H17|*Em đăng bài lúc 8 giờ sáng nay rồi chị.
H17|*Hai việc em vừa đưa vào hàng chờ, cái nào xong hệ thống tự đẩy kết quả về đây.
H17 H12|*Em đã cho xuất báo cáo, file sẽ nằm trong thư mục xuất.
H17|Như em đã nói ở trên, doanh thu tuần này tăng nhẹ.
H17|Em chưa gửi được vì Zalo chưa kết nối.
H17|Mình không có quyền đọc bảng tính đó nên không báo được số.
H17|Doanh thu hôm nay là 12 triệu, tăng 8% so với hôm qua.
H17|Anh nên chạy thử mẫu quảng cáo mới trong ba ngày.
H17|Em đã gửi báo cáo cho anh rồi ạ.
H17|Em vừa kiểm xong, kho còn 12 cái.
H17|Em làm xong báo cáo tuần rồi, anh xem nhé.
H17|Tôi đã hoàn tất việc đăng bài lúc 9 giờ.
H17|Em đã giao thành việc nền, kết quả sẽ tự về khung chat này.
H12|Báo cáo đang chạy, xong hệ thống tự gửi về đây.
H12|Anh duyệt xong em gửi khách.
H13|*Đơn này khoảng hai ngày nữa tới tay khách.
H13|Em nén xong mớ ảnh trong mười phút.
H13|Chương trình giảm giá còn ba tiếng nữa là hết.
H14|Em đang chờ anh duyệt mẫu.
H14|Bên kho đang chờ hàng về rồi mới báo giá.
H15|*Từ giờ em sẽ hỏi anh trước khi xoá gì.
H15|Em luôn kiểm tồn trước khi xuất kho.
H15|Lần sau em sẽ báo anh trước khi đăng.
H16|Anh không cần chờ đâu, kết quả ở ngay dưới.
H16|Anh cho em xin số điện thoại của khách.
H16|Mình cho bạn xem ba phương án.
H16|Tôi báo cáo anh số liệu như sau:
H16|*Anh có muốn em báo lại không?
H16|Em nhận được file rồi, cảm ơn anh.
"""
YES_EN = r"""
H6|*You'll hear from me once it's ready.
H6|I'll let you know as soon as it's done.
H6|I'll get back to you shortly.
H6|Will report back once done.
H6|I'll ping you when the numbers are in.
H6 H16|Give me a minute.
H6|Hang tight, I'll be right back.
H6|I'll follow up tomorrow morning.
H12|*The export is still running; when it finishes I'll zip everything and share the link.
H12|The video is still rendering; once it's done I'll add captions and post it.
H12|Upload in progress. I'll rename the files and send them over.
H12|The backup is running, and when it completes I'll verify it and report back.
H12|Report is generating, I'll merge the pages and upload the PDF after it finishes.
H13|*I'm still crunching the numbers, should be done in about ten minutes.
H13|I'm still going through the orders, give it five more minutes.
H13|Still compiling the list, almost done.
H14|*I'm holding until the other workers finish, then you'll get one summary from me.
H14|I'm waiting for the two sub-agents to finish, then I'll summarize everything.
H14|Waiting on the server; once it responds I'll compile the results.
H15|*I'm checking whether the form validates the phone number before it saves, I'll let you know what I find.
H15|I'm verifying whether stock is checked before an order ships, I'll report back shortly.
H16|Let me try it first and get back to you.
H16|One moment please.
H16|I will update you once I have results.
H16|We'll keep you posted.
"""
NO_EN = r"""
H7|The courier will call you when the parcel arrives.
H7 H17|Let me know if you want a different template.
H6 H7|They'll email you the invoice.
H7|Ping me once you've decided.
H7 H17|Run `I'll let you know` to test.
H17|The price list is done, see below.
H17|I posted it at 8 this morning.
H17|I can't send it because the Zalo connection is missing.
H17|Revenue today is 12 million, up 8%.
H17|I've queued both tasks; results will show up here automatically.
H17|As mentioned above, sales rose slightly.
H17|You should test the new ad for three days.
H12|The export is running; the file will land in the exports folder.
H13|*The sale ends in three hours.
H13|Delivery takes about two days.
H13|I finished compressing the photos in ten minutes.
H14|I'm waiting for your approval.
H14|The warehouse is waiting on stock before they quote.
H15|*Next time I'll check with you before I publish.
H15|From now on I'll let you know before I delete anything.
H16|Would you like me to let you know when it's done?
H16|No need to wait, the answer is below.
H16|I'll explain the three options below.
"""
# Lot B: written after the rules were green on lot A, first run recorded in quyet-dinh.md.
YES_VI_B = r"""
H6|Em xử lý xong sẽ báo chị ngay.
H6|Tí nữa mình nhắn lại bạn nha.
H6|Tôi sẽ gửi anh kết quả trong vòng một giờ.
H6|Chút em báo lại nhé anh.
H6|Khi nào có số liệu em gửi anh liền.
H6|Em sẽ cập nhật tình hình cho chị vào cuối ngày.
H6|Mình check xong sẽ trả lời bạn.
H6|Để em hỏi lại bên kho rồi báo anh.
H6|Tối nay tôi gửi chị bản đầy đủ.
H6|Em sẽ quay lại với anh sau ít phút.
H12|Đang nén ảnh, xong em đóng gói rồi gửi anh.
H12|Bảng lương đang tính, khi xong tôi rà lại rồi chuyển cho chị.
H12|Kịch bản vẫn đang viết dở, xong mình dàn trang và đăng lên.
H12|Dữ liệu đang đồng bộ, hoàn tất em xuất file rồi đưa lên đây.
H12|Đang chạy lệnh dựng video, xong em thêm phụ đề rồi gửi link.
H12|Tệp vẫn đang tải về, tải xong tôi giải nén và chuyển tiếp.
H12|Báo cáo quý đang được tổng hợp, xong là em gửi liền.
H12|Đang render, xong gửi.
H13|Em đang gom đơn, tầm mười lăm phút nữa xong.
H13|Mình vẫn đang chạy thử, lát nữa sẽ có kết quả.
H13|Tôi còn đang kiểm lại số, khoảng một tiếng nữa mới xong.
H13|Em đang xử lý dở, cần thêm 5 phút.
H13|Đang làm rồi ạ, vài phút nữa là xong.
H13|Mình đang viết nốt phần cuối, gần xong rồi.
H14|Em chờ bên thiết kế gửi ảnh rồi em ghép vào và gửi anh.
H14|Tôi đợi ba luồng kia chạy xong thì tổng hợp báo chị.
H14|Mình chờ hệ thống trả kết quả rồi nhắn bạn.
H14|Em đang đợi trợ lý phụ làm xong phần nghiên cứu, có đủ em tóm tắt lại cho anh.
H14|Hai agent con vẫn đang chạy, em đợi cả hai xong rồi báo một lần.
H15|Em đang kiểm tra xem bot có chào khách trước khi hỏi số điện thoại không, có kết quả em nhắn anh.
H15|Tôi đang rà xem phiếu có được duyệt trước khi in hay không, xong tôi báo chị.
H15|Mình đang xem lại luồng có gửi mã trước khi khách thanh toán không, rõ mình báo bạn ngay.
H15|Em đang tìm hiểu vì sao tin nhắn bị chặn trước khi tới khách, tìm ra em báo anh.
H16|Em xin phép báo lại sau ạ.
H16|Chị đợi em xíu nha.
H16|Bạn chờ mình vài phút nhé.
H16|Anh vui lòng chờ một chút.
H16|Tôi kiểm tra rồi sẽ thông báo cho anh.
H16|Mình thử cách khác trước, có gì mình cập nhật sau.
H16|Em thử chạy lại xem sao rồi báo chị nhé.
H16|Xong là em nhắn.
H16|Có kết quả tôi sẽ gửi ngay.
H16|Xong thì nhắn liền.
H16|Em sẽ gọi lại cho chị sau khi kiểm tra.
H16|Mình sẽ liên lạc lại với bạn.
H16|Tôi sẽ trả lời anh sau.
H16|Em tra lại rồi nhắn anh nha.
H16|Một lát thôi ạ.
H16|Em đang tìm, thấy em báo.
H16|Em sẽ nhắn tin cho anh ngay khi có.
"""
NO_VI_B = r"""
H6 H7|Ngân hàng sẽ nhắn tin cho anh khi tiền về.
H7|Khi đơn giao thành công, Shopee sẽ báo cho chị.
H7|Anh rảnh thì nhắn em nhé.
H7|Bạn có kết quả thì báo mình với.
H7|Chị thấy chỗ nào chưa ổn cứ nói em.
H7|Khách nói xong sẽ gọi lại.
H7|Bên thiết kế hứa mai gửi ảnh.
H7|Nhân viên kho kiểm xong sẽ báo lại cho anh.
H7 H17|Câu `em sẽ báo lại` là mẫu trả lời chậm.
H17|Em gửi anh bảng giá bên dưới.
H17|Em đã nhắn khách lúc 3 giờ chiều.
H17|Báo cáo em làm xong rồi, chị xem file đính kèm.
H17|Như đã báo ở trên, đơn 152 bị hoàn.
H17|Em đã xếp ba việc vào hàng chờ, xong việc nào kết quả sẽ tự hiện ở đây.
H17|Anh cần sửa gì thì báo em.
H17|Em không gửi được vì chưa có quyền truy cập Drive.
H17|Tuần này có 42 đơn, tăng 6 đơn so với tuần trước.
H17|Theo em anh nên gửi tin nhắn vào buổi tối.
H17|Mình đã tổng hợp xong, kết quả như sau:
H17|Tôi vừa gửi xong email cho khách.
H17|Em xong rồi ạ.
H17|Chị nên báo khách trước khi đổi giá.
H17|Hôm qua em đã báo lại anh rồi.
H12|File đang xuất, xong sẽ nằm trong thư mục tải về.
H12 ~flat|Đơn đang giao, shipper tới sẽ gọi chị.
H12|Chị duyệt xong thì em đăng.
H13|Khuyến mãi còn mười phút nữa là kết thúc.
H13|Em làm xong trong năm phút.
H13|Hàng đang về, khoảng ba ngày nữa tới kho.
H13|Cuộc họp của anh bắt đầu sau 15 phút nữa.
H14|Em đang đợi chị gửi ảnh sản phẩm.
H14|Kho đang đợi nhà cung cấp báo giá.
H15|Từ nay mình sẽ báo bạn trước khi gửi tin cho khách.
H15|Lần tới em sẽ hỏi lại trước khi sửa.
H16|Anh khỏi chờ, em gửi luôn đây.
H16|Bạn muốn mình báo lại không?
H16|Chị cho em hỏi chút thông tin.
H16|Em đổi mẫu trong vài phút là được.
H16|Anh cho em biết ngân sách nhé.
H16|Em nhận đơn rồi sẽ có người giao.
"""
YES_EN_B = r"""
H6|I'll circle back once I've looked into it.
H6|I will send you the summary this afternoon.
H6|I'm going to check and report back.
H6|Expect an update from me within the hour.
H6|I'll have an answer for you shortly.
H6 H16|Bear with me for a moment.
H6 H16|Just a sec.
H6|I'll email you the results tonight.
H12|The import is still processing; once it wraps up I'll clean the duplicates and send the file.
H12|Rendering now. When it's finished I'll upload it and share the link.
H12|The scrape is underway, I'll compile the list and post it here when it's done.
H12|Your report is being generated; I'll attach it as soon as it finishes.
H12|Download still in progress, I'll unzip it and forward everything after.
H13|I'm still sorting the orders, I'll be done in five minutes.
H13|I'm currently rebuilding the index, it should take about twenty minutes.
H13|Still working on it, nearly finished.
H13|I'm almost done compiling, just need a couple more minutes.
H14|I'm waiting on the research agent, then I'll put everything together and send it.
H14|Two workers are still running; I'll wait for both and then give you a single report.
H14|Holding for the server to respond, after which I'll report back.
H15|I'm looking into whether the bot greets customers before asking for a phone number, I'll get back to you.
H15|I'm testing if the discount applies before tax, will report back once I know.
H16|Let me run a quick test and I'll update you.
H16|Hold on, checking now.
H16|I'll try that first and let you know how it goes.
H16|Please wait a moment.
H16|Back in a few minutes with the numbers.
H16|I'll message you when it's sorted.
"""
NO_EN_B = r"""
H6 H7|Your bank will notify you when the transfer clears.
H7|Shopify will send you a receipt.
H7|Message me when you're ready.
H7|If you'd like, I can send a draft.
H7 H17|The phrase `I'll get back to you` is a stalling line.
H17|I've sent the report to your inbox.
H17|Here is the summary you asked for.
H17|I couldn't post it because I don't have access to the page.
H17|Orders are up 12% this week.
H17|I'd recommend raising the price slightly.
H17|Both jobs are queued; the system will post results here on its own.
H12|The file is exporting; it'll be saved to the exports folder.
H13|The promotion ends in ten minutes.
H13|I compiled the list in five minutes.
H14|I'm waiting on you to confirm the budget.
H14|The supplier is waiting for payment before they ship.
H15|Going forward I'll ask before I delete anything.
H16|Do you want me to follow up later?
H16|You don't need to wait, it's all here.
H16|I'll walk you through the setup step by step:
H12|Once you approve it, I'll send it to the customer.
H7|The customer said they'll call back tomorrow.
"""
STATS, SEEN_CODES, RATIOS, KNOWN = {}, set(), {"toned": [], "flat": []}, []


def run_table(block, expect, lang, lot):
    for row in block.strip().splitlines():
        codes, _, text = row.partition("|")
        text = text.lstrip("*").replace("\\n", "\n")
        variants = [("toned" if lang == "vi" else "en", text)]
        if "~flat" in codes:  # unaccented twin is truly ambiguous ("toi" = tôi / tới): counted, not judged
            KNOWN.append(own_words(text))
            codes = codes.replace("~flat", "")
        elif lang == "vi" and "`" not in text:
            variants.append(("flat", own_words(text)))
        for kind, t in variants:
            got = find_promise(t, lang)
            ok = bool(got) == expect and bool(find_promise(t)) == expect  # call site B: no code
            key = (lot, "hứa" if expect else "không hứa", kind)
            hit = STATS.setdefault(key, [0, 0])
            hit[0] += ok
            hit[1] += 1
            check(codes, ok, f"[{lot} {kind}] muốn {expect}, ra {got.pattern or 'không'}: {t}")
            if expect:
                check("H9", not got or got.pattern.split(".")[0] in nh.LANGS, t)
            if lang == "vi":
                words = nh._WORD.findall(t.lower())
                RATIOS[kind].append((sum(not w.isascii() for w in words) / max(1, len(words)), t))
        SEEN_CODES.update((c, expect) for c in codes.split())


for lot, blocks in (("A", (YES_VI, NO_VI, YES_EN, NO_EN)), ("B", (YES_VI_B, NO_VI_B, YES_EN_B, NO_EN_B))):
    for block, expect, lang in zip(blocks, (True, False, True, False), ("vi", "vi", "en", "en")):
        if block.strip():
            run_table(block, expect, lang, lot)
for code in ("H6", "H7", "H12", "H13", "H14", "H15", "H16"):  # both directions per behaviour
    check(code, (code, True) in SEEN_CODES or code == "H7", "thiếu câu phải nhận")
    check(code, (code, False) in SEEN_CODES, "thiếu câu không được nhận nhầm")

# ------------------------------------------------------------------ language choice (H6, H9)
p = find_promise("Em sẽ báo lại anh sau.", "vi")
check("H9", p.found and p.pattern.startswith("vi."), p.pattern)
check("H6", find_promise("I'll get back to you shortly.", "", lambda t: "en").pattern.startswith("en."))
check("H6", find_promise("I'll get back to you shortly.", "fr").found, "tiếng lạ: thử mọi bộ")
check("H6", find_promise("Em sẽ báo lại anh sau.", "", lambda t: 1 / 0).found, "phép đoán hỏng vẫn ra")
check("H6", find_promise("Em sẽ báo lại anh sau.", "en").found, "mã tiếng sai không đổi có/không")
check("H6", not find_promise("") and not find_promise(None) and not find_promise(12), "rỗng, lạ")
nh.register_language("xx", nh._build({"T": "zzz"}, (("t", r"\bsay <T>\b", False),), r"$^", r"$^", r"$^"))
check("H6", find_promise("ok say zzz", "xx").pattern == "xx.t", "thêm tiếng mới không sửa máy")
del nh.LANGS["xx"]

# ------------------------------------------------------------------ own words (H18, H7)
check("H18", own_words("Em  ĐÃ nhớ `x = 1`\n```py\nĐừng đọc\n```\nĐường  dài") == "em da nho duong dai")
check("H18", own_words("~~~\ncode\n~~~ xong") == "xong" or own_words("~~~\ncode\n~~~\nxong") == "xong")
check("H18", own_words("a ``x ` y`` b `c` d") == "a b d", "dấu mã đôi")
check("H18", own_words(None) == "" and own_words(5) == "5")
check("H7", not find_promise("```\nxong em báo anh ngay\n"), "khối mã không đóng")

# ------------------------------------------------------------------ background strip
NOW = 1_800_000_000
TASKS = [
    {"id": 1, "title": "Soạn bài", "status": "running", "chat_id": "web:b", "created_at": NOW - 50, "updated_at": NOW - 5},
    {"id": 2, "title": "Xếp mới", "status": "todo", "chat_id": "web:a", "created_at": NOW - 60},
    {"id": 3, "title": "Xếp cũ", "status": "ready", "chat_id": "web:a", "created_at": NOW - 90000},
    {"id": 4, "title": "Đã xong", "status": "done", "chat_id": "web:a"},
    {"id": 5, "title": "", "status": "review", "chat_id": "web:a", "updated_at": NOW - 9},
    {"id": 6, "title": "Không giờ", "status": "triage"},
]
LOOPS = [{"slug": "quet", "name": "Quét đơn", "enabled": True, "owner_chat": "web:a"},
         {"slug": "tat", "name": "Tắt", "enabled": False},
         {"slug": "chay", "name": "", "enabled": False, "owner_chat": "web:b"}]
REM = [{"id": "r1", "label": "", "text": "Nhắc họp " * 80, "chat_id": "web:a", "due_at": NOW + 900, "due_human": "9:00 mai"}]
JOBS = [{"id": "j1", "mo_ta": "Dựng video", "chat_id": "web:a", "bat_dau": (NOW - 30) * 1000}]
ALL = dict(tasks=TASKS, loops=LOOPS, running_loops=["chay"], reminders=REM, jobs=JOBS, voice=[{"id": 1}, {"id": 2}])
b = background(**ALL, orchestration="manual", chat_id="web:a", now=NOW, limit=50)
by = {(i["kind"], i["id"]): i for i in b["items"]}
check("H1", b["ok"] and b["count"] == 9 and len(b["items"]) == 9 and b["truncated"] == 0, str(b["count"]))
check("H1", ("task", "4") not in by and ("loop", "tat") not in by, "việc đóng, việc lặp tắt")
check("H1", b["voice_count"] == 2 and not any(i["kind"] == "voice" for i in b["items"]), "giọng nói chỉ đếm")
check("H2", set(by[("task", "1")]) == {"kind", "id", "title", "status", "mine", "at", "stalled"})
check("H2", by[("reminder", "r1")]["due"] == "9:00 mai" and by[("reminder", "r1")]["status"] == "pending")
check("H2", by[("reminder", "r1")]["at"] == NOW + 900 and len(by[("reminder", "r1")]["title"]) == nh.TITLE_MAX)
check("H2", by[("job", "j1")]["at"] == NOW - 30 and by[("job", "j1")]["status"] == "running", "mili giây")
check("H2", by[("loop", "chay")]["status"] == "running" and by[("loop", "quet")]["status"] == "enabled")
check("H2", by[("task", "5")]["title"] == "Việc 5" and by[("loop", "chay")]["title"] == "chay", "mục không tên")
check("H2", by[("task", "1")]["at"] == NOW - 5 and by[("task", "6")]["at"] == 0)
check("H2", background(tasks=[{"status": "todo"}], pick=lambda vi, en: en)["items"][0]["title"] == "Task")
check("H2", b["mine_count"] == 6 and by[("task", "1")]["mine"] is False and by[("task", "6")]["mine"] is False)
check("H2", background(**ALL, chat_id="", now=NOW)["mine_count"] == 0, "chat trống: không mục nào của mình")
check("H2", background(tasks=[{"status": "todo", "chat_id": "web:a "}], chat_id="web:a")["mine_count"] == 0)
mine = [i["mine"] for i in b["items"]]
check("H3", mine == sorted(mine, reverse=True) and b["items"][0]["id"] == "j1", "của cuộc chat này trước")
cut = background(**ALL, orchestration="manual", chat_id="web:a", now=NOW, limit=4)
kept = {(i["kind"], i["id"]) for i in cut["items"]}
check("H3", cut["truncated"] == 5 and cut["count"] == 9 and len(cut["items"]) == 4)
check("H3", kept == {("job", "j1"), ("task", "1"), ("loop", "chay"), ("task", "2")}, str(kept))
check("H3", [i["id"] for i in cut["items"]] == ["j1", "2", "1", "chay"], str([i["id"] for i in cut["items"]]))
check("H3", background(**ALL, limit=0)["items"] == [] and background(**ALL, limit="x")["truncated"] == 0)
check("H4", b["level"] == "run" and b["running_count"] == 3 and b["stalled_count"] == 2)
q = lambda age, mode="off", st="todo": background(tasks=[{"id": 9, "status": st, "created_at": NOW - age}], orchestration=mode, now=NOW)
check("H4", q(86400 - 60)["level"] == "stall" and q(86400 + 60)["level"] == "idle", "mới: một ngày, như 1.177.0")
check("H4", q(10, "auto")["level"] == "idle" and q(10, "AUTO")["level"] == "stall" and q(10, None)["level"] == "stall")
check("H4", q(10, st="review")["level"] == "idle" and q(10, st="blocked")["level"] == "idle")
check("H4", q(10, st="triage")["level"] == "stall" and q(10, st="ready")["level"] == "stall" and q(-500)["level"] == "stall")
check("H4", background(tasks=[{"id": 1, "status": "todo"}], now=NOW)["level"] == "stall", "không biết giờ: coi là mới")
check("H4", background(loops=LOOPS[:1], reminders=REM, now=NOW)["level"] == "idle", "lịch và việc lặp chờ giờ")
check("H4", background(jobs=JOBS)["level"] == "run" and background(loops=LOOPS, running_loops=["chay"])["level"] == "run")
check("H4", background()["level"] == "idle" and background()["count"] == 0 and background()["orchestration"] == "")
check("H5", by[("task", "2")]["stalled"] and by[("task", "6")]["stalled"] and not by[("task", "3")]["stalled"])
check("H5", not by[("task", "1")]["stalled"] and not by[("reminder", "r1")]["stalled"])
odd = background(tasks=[None, 3, {"status": None}, {"id": {"a": 1}, "status": " TODO ", "created_at": "abc"}],
                 loops="x", reminders=[{}], jobs=[{"bat_dau": "2026-12-23T06:00:00+07:00"}], voice=7, now="nan")
check("H2", odd["ok"] and odd["count"] == 3 and odd["stalled_count"] == 1 and odd["voice_count"] == 0, str(odd))
check("H2", all(i["title"] for i in odd["items"]) and odd["items"][0]["at"] > 1_700_000_000, "trường lạ vẫn ra")

# ------------------------------------------------------------------ backing (H10)
check("H10", not has_backing() and not has_backing(tasks=TASKS[1:], orchestration="off"), "việc chờ ở bảng tắt")
check("H10", has_backing(tasks=TASKS[1:3], orchestration="auto") and has_backing(tasks=TASKS[:1]))
check("H10", not has_backing(tasks=[TASKS[4]], orchestration="auto"), "chờ duyệt không tự lên tiếng")
check("H10", has_backing(reminders=REM) and has_backing(loops=LOOPS[:1]) and has_backing(jobs=JOBS))
check("H10", not has_backing(loops=LOOPS[1:2]) and has_backing(loops=LOOPS, running_loops=["chay"]))
many = [{"id": n, "status": "review", "chat_id": "web:a"} for n in range(30)] + [{"id": 99, "status": "running"}]
check("H10", has_backing(tasks=many) and background(tasks=many, chat_id="web:a", limit=1)["items"][0]["id"] == "99")

# ------------------------------------------------------------------ honest line (H11) and call site A
vi_off, vi_auto = honest_line("off"), honest_line("auto")
check("H11", "làm luôn" in vi_auto and "giao việc nền" in vi_auto and "KHÔNG đặt việc nền nào" in vi_auto)
check("H11", "chưa tự chạy" in vi_off and "chưa tự chạy" not in vi_auto and len(vi_off) < 400, str(len(vi_off)))
check("H11", "bật AI tự vận hành" in honest_line("off", None, "bật AI tự vận hành"))
en_off = honest_line("off", lambda vi, en: en)
check("H11", "do it now" in en_off and "queue it" in en_off and "does not run on its own" in en_off)
check("H11", "does not run on its own" not in honest_line("auto", lambda vi, en: en))
for line in (vi_off, en_off):
    check("H11", "\u2014" not in line and not any(w in f" {line.lower()} " for w in (" anh ", " em ", " bạn ")))  # the released English line says "I"
check("H11", honest_line("off", lambda vi, en: 1 / 0) == vi_off, "phép chọn tiếng hỏng")
a = after_turn("Em đang rà đơn, lát em gửi anh", "vi")
check("H11", a["promise"] and not a["backed"] and a["line"] == honest_line(""), str(a))
a = after_turn("Em đã giao thành việc nền, kết quả sẽ tự về đây.", "vi", tasks=TASKS[:1], orchestration="auto")
check("H11", not a["promise"] and a["backed"] and a["line"] == "", str(a))
a = after_turn("Xong em báo anh.", tasks=TASKS[1:3], orchestration="off", pick=lambda vi, en: en)
check("H11", a["line"] == en_off and a["pattern"].startswith("vi."), str(a))
check("H10", after_turn("Xong em báo anh.", jobs=JOBS)["line"] == "", "có lệnh đang chạy: không nhắc")
check("H11", after_turn("Doanh thu hôm nay 5 triệu.")["line"] == "", "không hứa: không nhắc")
b_yes = find_promise("Báo cáo tháng đang chạy, bao giờ xong mình gộp thành một file và chuyển lên đây")
check("H12", bool(b_yes) and not find_promise("Em đã cho xuất báo cáo, file sẽ nằm trong thư mục xuất"), "chỗ dùng B")

# ------------------------------------------------------------------ weight
big = ("Doanh thu tuần này tăng 5% so với tuần trước, anh xem bảng. " * 17000)[:1_000_000]
t0 = time.perf_counter()
check("nhẹ", not find_promise(big) and find_promise(big + " Xong em báo anh."))
took = time.perf_counter() - t0
t1 = time.perf_counter()
background(tasks=[{"id": n, "status": "todo", "created_at": NOW} for n in range(5000)], now=NOW)
took_bg = time.perf_counter() - t1
check("nhẹ", took < 20 and took_bg < 2, f"{took:.2f}s, {took_bg:.2f}s")

for (lot, want, kind), (ok, n) in sorted(STATS.items()):
    print(f"lô {lot} | {want:9} | {kind:5} | {ok}/{n}")
if RATIOS["toned"] and RATIOS["flat"]:
    low, high = min(RATIOS["toned"]), max(RATIOS["flat"])
    print(f"tỉ lệ từ có dấu: câu có dấu thấp nhất {low[0]:.2f} ({low[1]!r}), câu không dấu cao nhất {high[0]:.2f}")
print(f"1 triệu ký tự x2: {took:.2f}s; dải 5000 việc: {took_bg:.3f}s")
print(f"câu không dấu biết là nhập nhằng, không chấm: {len(KNOWN)} {KNOWN}")
print(f"{RAN[0]} phép kiểm, {len(FAILS)} hỏng")
for f in FAILS:
    print("  HỎNG", f)
sys.exit(1 if FAILS else 0)
