"""Sets of sentences with known answers. OWN was written before the word table; LONG, in the json file beside
this one, before the scoring was redone: long descriptions of one brand, half of its sentences held back;
its "tune2" and "held2" before the third round: everyday talk, and requests of kinds that went wrong;
"shop", "tune4", "held4" before the fourth: [brain, sentence, skill or "?" for nothing sure, earlier message]."""
import json
import os


SAMPLE_SKILLS = """
background-remover | Design | Cut the subject out of a photo and put it on a clean white background.
banner-design | Design | Design banners and covers for shops and events: layout, colours, export sizes.
bao-hanh-doi-tra | Chăm khách | Soạn câu trả lời khi khách đòi đổi, trả hay bảo hành hàng, theo chính sách cửa hàng.
bao-tri-may-pha | Vận hành | Lịch vệ sinh, bảo trì máy pha cà phê và tủ lạnh.
cham-cong-tinh-luong | Nhân sự | Tính lương tháng từ bảng chấm công: ngày công, tăng ca, tạm ứng, bảo hiểm.
contract-drafting | Legal | Draft and check lease, supply and sales contracts; flag risky clauses.
dam-phan-nha-cung-cap | Mua hàng | Chuẩn bị lời đàm phán giá và công nợ với nhà cung cấp.
dat-ten-san-pham | Sáng tạo | Nghĩ tên cho món mới, cửa hàng, dòng sản phẩm; mỗi tên kèm lý do.
event-checklist | Ops | Plan an opening day or a small event: tasks, budget, timeline, helpers.
flashcards-maker | Learning | Turn notes into flashcards and a quiz for learning vocabulary.
gift-finder | Personal | Suggest gifts by person, occasion and budget.
google-maps-review | Chăm khách | Trả lời đánh giá trên Google Maps, cả lời khen lẫn lời chê, giọng bình tĩnh.
inventory-count | Kho | Kiểm kê kho cuối tháng: đối chiếu số trên sổ với số đếm, liệt kê chỗ lệch.
logo-ideas | Design | Sketch logo concepts and colour palettes for a brand.
market-price-watch | Mua hàng | So giá cùng một mặt hàng ở nhiều chỗ bán và báo chỗ rẻ nhất.
menu-translation | Language | Translate restaurant menus into English, Korean and Chinese.
notes-cleanup | Cá nhân | Dọn ghi chú lộn xộn thành dàn ý gọn.
onboarding-nhan-vien | Nhân sự | Kế hoạch bảy ngày đầu cho nhân viên mới: việc học, người kèm, bài kiểm.
podcast-editor | Audio | Edit podcast episodes: cut silence, level volume, write show notes.
qr-code-maker | Công cụ | Tạo mã QR cho link, wifi, chuyển khoản; xuất ảnh để in.
regex-helper | Dev | Write and explain regular expressions.
server-backup | DevOps | Back up and restore a Linux server: databases, files, schedule.
survey-builder | Research | Build customer surveys and summarise the answers.
tax-filing-notes | Finance | Papers and deadlines for the quarterly tax filing of a household business.
thiep-moi | Sáng tạo | Viết lời thiệp mời khai trương, sinh nhật, tân gia.
unit-test-writer | Dev | Write unit tests for existing functions and run them.
vietnamese-poem | Sáng tạo | Làm thơ lục bát, thơ bốn chữ tặng người thân.
voice-transcriber | Audio | Transcribe voice recordings to text with speaker names.
web-scraper | Dev | Collect data from web pages into a table.
xep-ca-lam | Nhân sự | Xếp ca làm trong tuần theo người rảnh và giờ đông khách.
"""
SAMPLE_ASKS = """
cắt nền tấm hình chậu sen đá cho trắng tinh => background-remover | dịch thực đơn quán sang tiếng Hàn => menu-translation | khách đòi trả cái áo mặc rồi, trả lời sao giờ => bao-hanh-doi-tra | tháng này Tí tăng ca 12 tiếng, tính lương giúp => cham-cong-tinh-luong
gỡ băng đoạn ghi âm buổi phỏng vấn ra chữ => voice-transcriber | coi giùm hợp đồng mua bán xe có điều khoản nào bất lợi => contract-drafting | nghĩ giúp mấy cái tên cho ly trà đào mới => dat-ten-san-pham | có người chê quán một sao trên google maps => google-maps-review
sắp mở chi nhánh hai, ngày khai trương cần chuẩn bị việc gì => event-checklist | viết lời mời khai trương gửi khách quen => thiep-moi | đếm kho cuối tháng bị lệch so với sổ => inventory-count | làm mã quét để khách vào wifi => qr-code-maker
soạn vài câu hỏi khảo sát khách về hương vị mới => survey-builder | quý này hộ kinh doanh nộp thuế cần giấy tờ gì => tax-filing-notes | sao lưu máy chủ mỗi đêm => server-backup | viết bài kiểm thử cho hàm tính phí giao => unit-test-writer
gom dữ liệu từ trang web này vào bảng => web-scraper | làm bài thơ lục bát tặng mẹ => vietnamese-poem | xếp ca tuần sau, chị Hoa bận thứ năm => xep-ca-lam | mua quà gì tặng sếp nữ, tầm 500 nghìn => gift-finder
phác vài mẫu logo cho tiệm hoa => logo-ideas | thiết kế ảnh bìa fanpage dịp Tết => banner-design | học từ mới tiếng Anh bằng thẻ ghi nhớ => flashcards-maker | cắt chỗ im lặng trong tập podcast => podcast-editor
nhân viên mới vào thứ hai, tuần đầu cho học gì => onboarding-nhan-vien | đàm phán với bên giao sữa để được giá tốt hơn => dam-phan-nha-cung-cap | chỗ nào bán hạt điều rẻ nhất => market-price-watch | máy pha bao lâu vệ sinh một lần => bao-tri-may-pha
dọn lại đống ghi chú này cho gọn => notes-cleanup | biểu thức chính quy bắt số điện thoại Việt Nam => regex-helper | cat nen tam hinh nay giup => background-remover | tinh luong thang nay cho ca quan => cham-cong-tinh-luong
dich thuc don sang tieng Trung => menu-translation | lam tho tang vo => vietnamese-poem | cut the background out of this photo => background-remover | restore yesterday's database backup => server-backup
which papers do I need for the quarterly tax filing => tax-filing-notes | dùng bao-hanh-doi-tra cho ca này => bao-hanh-doi-tra | thêm vài cái nữa đi [tin trước: nghĩ tên cho món bánh mới] => dat-ten-san-pham | được rồi, tiếp phần sau [tin trước: soạn hợp đồng cung cấp rau] => contract-drafting
"""
SAMPLE_NONE = ("alo|ok em|hay đấy|em tên gì|good morning|về nhà chưa|mở nhạc đi|đang bản mấy vậy|"
               "anh vừa ăn cơm xong|chìa khoá tủ để đâu rồi|đội nào vô địch năm ngoái|ai là tổng thống Pháp")

OWN_SKILLS = """
invoice-reader | Finance | Extract vendor, date and totals from scanned invoices and receipts. || video-subtitles | Video | Add subtitles and captions to short videos, with timing.
email-ban-hang | Bán hàng | Viết email bán hàng và chuỗi thư chăm sóc khách cũ. || tom-tat-hop | Văn phòng | Tóm tắt biên bản họp thành quyết định, người phụ trách, hạn chót.
job-post-writer | HR | Write job descriptions and recruitment posts, plus interview questions. || seo-audit | Marketing | Audit a website for search engine ranking: keywords, titles, page speed.
nhac-cong-no | Tài chính | Soạn tin nhắc khách trả nợ, từ nhẹ nhàng tới cứng rắn. || recipe-costing | Kitchen | Work out ingredient cost per dish and a selling price.
travel-planner | Personal | Plan trips: flights, hotels, daily itinerary and packing list. || tiktok-script | Video | Kịch bản video ngắn TikTok, Reels: câu mở đầu, cảnh quay, lời kêu gọi.
sql-optimizer | Dev | Speed up slow SQL queries and design indexes. || pdf-tools | Documents | Merge, split, compress and sign PDF files.
quang-cao-facebook | Marketing | Lập chiến dịch quảng cáo Facebook: đối tượng, ngân sách, mẫu quảng cáo. || cash-flow-forecast | Finance | Forecast cash flow for the next months from income and expenses.
code-reviewer | Dev | Review pull requests for bugs, style and security. || phan-tich-doi-thu | Marketing | Phân tích đối thủ cạnh tranh: giá, điểm mạnh, điểm yếu, khe hở.
meal-planner | Health | Weekly healthy meal plans with calories and a shopping list. || photo-retouch | Design | Retouch product photos: brighten, crop, sharpen, resize for marketplaces.
quy-trinh-sop | Vận hành | Viết quy trình làm việc từng bước cho nhân viên cửa hàng. || data-charts | Data | Turn a table of numbers into charts and a dashboard.
bao-gia | Bán hàng | Lập báo giá gửi khách: hạng mục, đơn giá, điều kiện thanh toán. || speech-writer | Writing | Write speeches and toasts for weddings, parties and company events.
docker-deploy | DevOps | Deploy apps with Docker to a VPS, set up domains and SSL. || mo-ta-san-pham | Bán hàng | Viết mô tả sản phẩm cho Shopee, Lazada, website.
trademark-check | Legal | Check whether a brand name is already registered and how to register a trademark. || bedtime-stories | Family | Write short bedtime stories for children.
delivery-routes | Ops | Plan delivery routes and compare shipping fees between carriers. || danh-gia-kpi | Nhân sự | Đặt KPI và viết nhận xét đánh giá nhân viên hằng quý.
proofreader | Writing | Fix spelling, grammar and tone in a text. || khuyen-mai | Bán hàng | Nghĩ chương trình khuyến mãi, giảm giá, tặng quà theo mùa.
workout-coach | Health | Build exercise routines for home or gym. || fanpage-calendar | Marketing | Plan a monthly content calendar for social media posts.
"""
OWN_ASKS = """
đọc mấy tờ hoá đơn chụp này rồi ghi ra tổng tiền => invoice-reader | chèn phụ đề cho clip này giúp anh => video-subtitles | viết thư chào bán gói mới gửi khách cũ => email-ban-hang | tóm tắt cuộc họp sáng nay, ai làm gì hạn bao giờ => tom-tat-hop
đăng tin tuyển nhân viên thu ngân => job-post-writer | sao web anh tìm trên google không thấy đâu => seo-audit | chú Bảy nợ ba tháng rồi chưa trả, nhắn sao cho khéo => nhac-cong-no | một tô bún bò tốn bao nhiêu tiền nguyên liệu, bán giá nào => recipe-costing
lên lịch đi Đà Lạt ba ngày hai đêm cho cả nhà => travel-planner | viết kịch bản quay tiktok giới thiệu tiệm bánh => tiktok-script | câu truy vấn này chạy chậm quá, tối ưu giúp => sql-optimizer | ghép ba file pdf thành một => pdf-tools
chạy quảng cáo facebook 200 nghìn một ngày thì nhắm ai => quang-cao-facebook | ba tháng tới có đủ tiền mặt trả nhà cung cấp không, dự báo giúp => cash-flow-forecast | xem lại đoạn mã này có lỗi gì trước khi gộp => code-reviewer | quán đối diện đang cạnh tranh với mình, phân tích xem họ hơn gì => phan-tich-doi-thu
thực đơn ăn kiêng cả tuần cho anh giảm cân => meal-planner | ảnh sản phẩm tối quá, chỉnh sáng lên => photo-retouch | viết quy trình mở cửa hàng buổi sáng cho nhân viên => quy-trinh-sop | vẽ biểu đồ doanh thu từ bảng này => data-charts
làm báo giá 50 bộ bàn ghế cho công ty chị Mai => bao-gia | viết bài phát biểu đám cưới con gái => speech-writer | đưa ứng dụng lên vps rồi gắn tên miền => docker-deploy | viết mô tả áo khoác để đăng shopee => mo-ta-san-pham
tên thương hiệu này có ai đăng ký nhãn hiệu chưa => trademark-check | kể chuyện cho bé trước khi ngủ => bedtime-stories | so phí ship giữa các đơn vị vận chuyển => delivery-routes | viết nhận xét đánh giá nhân viên quý này => danh-gia-kpi
sửa lỗi chính tả đoạn này => proofreader | nghĩ chương trình giảm giá dịp 8/3 => khuyen-mai | bài tập ở nhà cho người đau lưng => workout-coach | lên lịch đăng bài cả tháng cho fanpage => fanpage-calendar
viet mo ta san pham cho cai tui nay => mo-ta-san-pham | nhac khach tra no giup anh => nhac-cong-no | tom tat bien ban hop chieu qua => tom-tat-hop | ve bieu do doanh thu thang nay => data-charts
merge these two PDFs into one file => pdf-tools | my query is slow, which index should I add => sql-optimizer | plan a 5 day trip to Japan => travel-planner | fix the grammar in this paragraph => proofreader
write a job description for a barista => job-post-writer | chạy bao-gia cho anh Hùng nhé => bao-gia | ừ làm tiếp đi [tin trước: viết kịch bản tiktok bán nước mắm] => tiktok-script
"""
OWN_NONE = ("chào em|cảm ơn em nhiều nhé|hôm nay thứ mấy|trời mưa to quá|thủ đô nước Úc là gì|anh đang kẹt xe|"
            "sao im re vậy|haha vui thật|what time is it|mai gặp lại nha|con mèo nhà anh dễ thương ghê|"
            "em có khoẻ không")


def skills(text):
    out = []
    for line in text.strip().replace(" || ", "\n").splitlines():
        slug, group, description = (part.strip() for part in line.split("|", 2))
        out.append({"slug": slug, "name": slug.replace("-", " ").capitalize(), "group": group,
                    "description": description, "path": ""})
    return out


def asks(text):
    out = []
    for line in text.strip().replace(" | ", "\n").splitlines():
        ask, slug = line.rsplit(" => ", 1)
        ask, _, before = ask.partition(" [tin trước: ")
        out.append((ask, [before.rstrip("]")] if before else [], slug))
    return out


SETS = {"sample": (SAMPLE_SKILLS, SAMPLE_ASKS, SAMPLE_NONE), "own": (OWN_SKILLS, OWN_ASKS, OWN_NONE)}


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "skill_cases_long.json"), encoding="utf-8") as _file:
    LONG = json.load(_file)
BRAINS = {**{name: skills(one[0]) for name, one in SETS.items()}, "shop": skills("\n".join(LONG["shop"]))}
LONG_SKILLS = BRAINS["long"] = [{"name": "", "path": "", **skill} for skill in LONG["skills"]]
