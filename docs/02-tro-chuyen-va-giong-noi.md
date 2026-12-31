# Trò chuyện & giọng nói

***Tiếng Việt** · [English](en/02-chat-and-voice.md)*

Khung chat là nơi bạn dùng Naota nhiều nhất. Gõ chữ thì Naota trả lời bằng chữ. Bấm mic gọi Naota
thì Naota nói thành tiếng. Trang này kể hết về khung chat: phím tắt, lệnh gạch chéo, các nút dưới
mỗi tin nhắn, cách chọn giọng đọc, và cách nhờ Naota tạo ảnh.

Chưa cài đặt xong lần đầu thì đọc [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md) trước.

## Khung chat làm được gì

Mọi việc với Naota gom về một chỗ:

- Nhập câu hỏi giống như khi nhắn tin thường ngày.
- Bấm mic để gọi Naota và nói như gọi điện thoại. Bạn ngừng nói là Naota tự gửi.
- Naota trả lời bằng chữ. Đang trong cuộc gọi thì Naota nói thêm thành tiếng.
- Đính kèm file hay ảnh vào tin nhắn để Naota đọc.
- Naota chèn ảnh, file, sơ đồ và trang HTML vào câu trả lời để bạn xem ngay tại chỗ.
- Quả cầu tri thức phản ứng theo âm thanh: sáng lên khi đang nghe và khi đang đọc.

Câu trả lời do **engine bạn đang chọn** xử lý, không mặc định là Claude. Engine có thể là Claude
Code, ChatGPT (Codex), OpenRouter, OpenAI API, Anthropic API hay Google Gemini API. Badge nhỏ cạnh
chữ TRÒ CHUYỆN cho biết engine và model THẬT vừa chạy lượt đó. Engine nào cũng gọi được công cụ và
nguồn dữ liệu của Naota qua MCP Hub, không riêng gì Claude. Chi tiết ở
[Models & engine](10-models-va-engine.md).

Trong lúc Naota nghĩ, cuối khung chat có một chip hoạt động gồm ba chấm nhảy, một dòng trạng thái
("Naota đang suy nghĩ...", "✓ Nhận data - đang phân tích...", "✍ Đang soạn câu trả lời...") và đồng
hồ đếm giây. Số giây chỉ hiện từ giây thứ 3 trở đi.

## Chat ở đâu trong Naota

Có **hai** chỗ để chat. Cả hai dùng chung một cuộc hội thoại, nên chuyển qua lại không mất gì.

### Màn chính "Naota"

Trên rail điều hướng bên trái, chọn **Bản đồ bộ não** (mục đầu tiên). Đây cũng là màn hiện ra đầu
tiên khi mở dashboard (mặc định ở cổng 7777).

| Khu | Nằm ở | Có gì |
|---|---|---|
| BỘ NÃO | Cột trái | Cây thư mục của brain đang chọn, ô **Tìm ghi chú...**, hai cách lọc **Tên** / **Nội dung**, và ba nút **＋** (tạo file), **📁** (tạo thư mục), **⟳** (làm mới cây) |
| Đồ thị tri thức và trạng thái | Giữa màn | Mạng ghi chú, dòng chữ trạng thái (ĐANG CHỜ BẠN, ĐANG LẮNG NGHE...), dải số **AGENTS** / **SKILLS** / **WORKFLOWS** ở dưới đáy |
| TRÒ CHUYỆN | Cột phải | Lịch sử chat, badge engine, nút **⛶** để sang trang Trò chuyện |
| Khung nhập | Dưới cùng | Một thẻ bo tròn gồm file đính kèm, ô gõ chữ, rồi hàng nút: **＋**, chip model, chip Mức nghĩ, tia sét Fast mode, chip thư mục đang ghim (nếu có), mic và nút gửi (khi đang chạy thì nút gửi thành nút dừng) |

Cột trái **không còn** bảng thẻ số liệu kinh doanh nữa. Giờ đó là Vault explorer: bấm vào một note
là sửa được ngay trên màn hình (xem [Quản lý tệp tin](05-quan-ly-tep-tin.md)). Bấm vào số AGENTS,
SKILLS hay WORKFLOWS thì sang thẳng trang tương ứng trong nhóm **Đội ngũ**.

### Trang "Trò chuyện" dành riêng

Trên rail, chọn **Hội thoại** (ngay dưới Bản đồ bộ não). Đây là trang chat chiếm cả màn hình, không có
quả cầu, không có cây vault:

- Cột trái là **lịch sử hội thoại**: mở lại, tìm, đổi tên, xoá phiên cũ.
- Thanh trên cùng ghi **Hội thoại**, bên phải là badge engine.
- Phần chat, chip file đính kèm, thanh model và thanh nhập **chính là** những thứ của màn Naota được
  đem sang. Vì vậy tin nhắn, file đang đính kèm và lượt đang chạy vẫn còn nguyên.

Dùng trang này khi chỉ muốn một màn rộng để chat. Muốn thấy quả cầu và cây thư mục thì quay về mục
**Bản đồ bộ não**.

## Dùng từng bước

### Bước 1 - Hỏi bằng cách gõ chữ

1. Bấm vào ô nhập ở dưới cùng (chỗ ghi "Nói với Naota, gõ ở đây, hoặc kéo/dán file vào...").
2. Gõ câu hỏi.
3. Nhấn **Enter** để gửi. Muốn xuống dòng trong cùng tin nhắn thì nhấn **Shift + Enter**.
4. Cũng có thể bấm nút gửi hình mũi tên nằm ở góc phải của thanh nhập.

Câu trả lời hiện dần ở cột TRÒ CHUYỆN bên phải, chữ chạy ra ngay khi Naota đang viết.

### Bước 2 - Gọi Naota bằng giọng: bấm mic

Nút mic (hình micro to, bên trái thanh nhập) là nút **gọi Naota**, giống gọi điện thoại:

1. Bấm mic một lần. Nút chuyển màu đỏ thành **Cúp máy**, và một **thanh gọi** hiện ngay trên khung
   chat. Thanh này có tên đường gọi (ví dụ **ChatGPT Live**), trạng thái (Đang lắng nghe, Naota đang nói,
   Đang xử lý, Đang chờ), đồng hồ cuộc gọi, nút **Tắt mic** và nút **Cúp máy**.
2. Cứ nói tự nhiên. Lời của cả hai bên hiện thành bong bóng chat như tin thường, nên bảng số, file
   hay kết quả công việc vẫn hiện đủ.
3. Muốn chen ngang khi Naota đang nói thì cứ nói, Naota sẽ thôi đọc để nghe. Câu trả lời đang viết
   dở vẫn được viết nốt vào khung chat. Nói thêm lúc Naota đang trả lời cũng không làm nó dừng: câu
   của bạn được giữ lại, và Naota trả lời nó ngay khi xong câu đang trả lời. Cuộc gọi chỉ dừng khi
   bạn cúp máy.
4. Kết thúc: bấm **Cúp máy** (trên thanh gọi, hoặc chính nút mic), hay nhấn **Esc**.

Naota tự chọn đường gọi. Nếu bạn đã nối gói ChatGPT thì dùng **ChatGPT Live**. Không thì dùng Live bằng
API key nếu có. Còn không nữa thì dùng đường **Chung** (trình duyệt nghe, giọng Edge đọc; trong Cài đặt ghi là **Cơ bản**). Khi ChatGPT
Live chưa mở được, cuộc gọi tự chuyển xuống đường Cơ bản và báo một dòng. Phím Cách (Space) không còn
mở mic.

Lần đầu bấm mic, trình duyệt sẽ hỏi quyền dùng micro. Hãy bấm cho phép. Nếu từ chối, Naota không nghe
được và sẽ báo cần cấp quyền microphone cho trang này.

Trong cuộc gọi, khi bạn bắt đầu nói thì Naota **tạm dừng** phần đang đọc để nghe. Nếu trong 2 giây đó
bạn nói thành câu thật, Naota dừng hẳn, và tin kế tiếp của bạn mang theo câu Naota đang đọc dở. Nhờ
vậy Naota trả lời tiếp từ chỗ đó chứ không đọc lại từ đầu. Nếu chỉ là tiếng ho hay tiếng động, Naota
đọc tiếp từ chỗ đã dừng. Naota đo độ to của giọng qua luồng mic đã khử tiếng vọng (phải nói liền
chừng 0,5 giây, to hơn hẳn tiếng nền), nên tiếng loa của chính Naota không tự làm nó ngừng. Cơ chế này
luôn bật.

Chen ngang chỉ có tác dụng khi **mic đang mở**. Mic đã tắt thì dù Naota đang đọc, tiếng động trong
phòng cũng không bật mic lại được.

### Nói "khoan", "thôi": Naota hiểu

- **"Khoan"**, **"đợi chút"**, **"từ từ"**, **"để mình nghĩ"** (hoặc "wait", "hold on"): Naota không
  gửi gì, ngừng đọc nếu đang đọc, và hiện **ĐANG CHỜ BẠN**. Bạn nói tiếp câu thật là nó gửi như
  thường. Im lặng 90 giây thì nó thôi chờ.
- **"Thôi"**, **"dừng lại"**, **"đủ rồi"** (hoặc "stop"): đang đọc thì im ngay, đang nghĩ thì bấm giúp
  nút Dừng. Không gửi gì cả.
- Chỉ những câu **ngắn, đúng cụm đó** mới được hiểu là lệnh. Câu "Khoan, mở Chrome" vẫn là một tin
  nhắn bình thường.

Naota cũng tự chờ lâu hơn khi câu bạn nói kết thúc bằng "và", "nhưng", "thì" hay dấu phẩy, vì lúc đó
bạn thường chưa nói xong. Còn lại, Naota gửi câu sau 1,2 giây im lặng. Nếu bản cũ trên máy đó bạn đã
chọn một mức khác thì mức đó vẫn được dùng.

### Điều khiển Naota và máy tính bằng lời

Chỉ cần nói (hoặc gõ). Naota dùng đúng công cụ và báo lại kết quả thật:

- **"Mở trang Việc"**, **"mở file tên X"**, **"cho xem việc vừa giao"**, **"cuộn xuống"**: dashboard
  tự mở đúng chỗ và Naota nói "đã mở". Việc này chỉ chạy khi đang có một tab Naota mở.
- **"Mở Chrome"**, **"bật Excel lên"**, **"mở trang youtube.com"**, **"tắt Chrome"**, **"đang mở app
  nào"**: Naota mở hoặc đóng app trên **chính máy đang chạy Naota**. Đóng app là đóng nhẹ nhàng (app
  còn tài liệu chưa lưu sẽ tự hỏi lưu). Nói "ép tắt" thì Naota tắt hẳn. Nếu Naota chạy trong Docker
  trên máy chủ, nó sẽ nói rõ là không điều khiển được máy của bạn.
- Đang bôi đen một đoạn chữ mà nói "tóm tắt đoạn này" thì Naota biết bạn chỉ đoạn nào, không hỏi lại.

### Bước 3 - Nghe Naota trả lời bằng giọng

Trong cuộc gọi, Naota **nói thành tiếng** mọi câu trả lời, và đồ thị sáng theo nhịp giọng.

- Cúp máy (nút **Cúp máy**, nút mic hoặc **Esc**) là Naota im ngay.
- Gõ chữ khi không trong cuộc gọi thì Naota chỉ trả lời bằng chữ.
- Không còn nút loa hay công tắc giọng riêng: có đang gọi hay không quyết định Naota có nói hay không.

Muốn đổi giọng thì vào **Cài đặt → Giọng nói**. Phần **Cài đặt Giọng nói** ở dưới có nói rõ.

### Bước 4 - Dừng khi Naota đang trả lời

Khi Naota đang nghĩ hoặc đang đọc, nút gửi trên thanh nhập đổi thành **nút dừng** (hình vuông). Bấm vào
là ngắt lượt đang chạy và ngừng đọc ngay, trạng thái về ĐANG CHỜ BẠN. Gõ **`/stop`** rồi Enter cũng có tác
dụng y như vậy.

**Esc là cúp máy, không phải dừng câu trả lời.** Esc tắt mic và tắt giọng, còn câu trả lời vẫn được
viết tiếp thành chữ. Esc cũng đóng popup đang mở. Chú thích trên nút dừng còn ghi "(Esc)" là chữ sót
lại từ bản cũ.

Nút dừng chỉ dừng **phiên bạn đang xem**. Phiên khác đang chạy nền vẫn chạy tiếp. Xem
[Phiên hội thoại](04-phien-hoi-thoai.md).

### Gửi thêm việc khi Naota đang làm

Lúc Naota đang làm, bạn vẫn gõ và gửi tiếp được, giống Claude Code hay Codex. Gõ chữ vào ô nhập là nút
gửi hiện lại ngay cạnh nút dừng (chú thích "Gửi bổ sung cho việc đang làm"). Trên máy tính nhấn Enter cũng
được. Việc đang làm **không bị dừng**:

- Với Claude Code và các bộ não dùng API key, Naota đọc tin mới ở **bước kế tiếp** (sau lần dùng công
  cụ đang chạy) rồi làm luôn. Tin là lời sửa hướng thì Naota áp dụng ngay. Tin là việc mới thì Naota
  nhận thêm, làm song song nếu được, và trả lời cả hai.
- Codex (gói ChatGPT) cũng đọc tin mới ngay trong lượt, giống phím Enter của chính ứng dụng Codex. Tin
  gửi lúc Codex đang chạy lệnh được chèn vào bước kế tiếp. Tin gửi lúc Codex đang viết câu cuối thì
  Codex làm thêm một vòng trong cùng lượt để trả lời nốt. Muốn quay về cách cũ (để tin chờ tới lượt
  sau) thì đặt biến môi trường `NAOTA_CODEX_STEER=0` rồi khởi động lại Naota.
- Với Grok Build và Antigravity CLI (chạy một mạch, không nhận tin giữa chừng), hoặc khi Naota đang
  viết câu trả lời cuối, tin của bạn **tự thành lượt kế tiếp** ngay khi việc hiện tại xong. Không tin
  nào bị mất.

Dưới tin bạn vừa gửi có một dòng nhỏ cho biết tin đó đang ở đâu: "Việc đang làm vẫn tiếp tục, Naota sẽ đọc tin này ở bước sau", "Naota đã đọc tin này", "Xong việc trước mắt là Naota làm tin này liền" hoặc "Naota đang làm tin này". Bạn gửi được nhiều tin liền nhau, Naota đọc đúng thứ tự. Muốn bỏ hẳn việc đang làm thì
vẫn bấm nút dừng như cũ.

Telegram, Discord, Slack, Lark, Messenger và Zalo cũng vậy. Trước kia bot trả lời "Đang xử lý câu
trước, gửi /stop" rồi bỏ luôn tin đó. Giờ bot đáp một dòng ngắn: "↪ Đã nhận, Naota đọc tin này ngay ở bước kế tiếp" hoặc "📥 Đã nhận, Naota làm tin này ngay sau câu đang trả lời", rồi làm đúng theo hai
cách ở trên. Gửi /stop thì dừng việc đang làm và bỏ luôn các tin đang chờ. Bot chăm sóc khách (chế độ
người thật) giữ cách cũ: không đáp gì, gộp các tin khách nhắn thêm vào lượt sau.

## Các lệnh bắt đầu bằng dấu gạch chéo "/" trong ô chat

Gõ dấu **`/`** là một menu lệnh hiện ngay phía trên ô gõ. Gõ **ở đầu ô nhập hay giữa câu đều được**.

Đứng đầu danh sách là ba lệnh phiên:

| Lệnh | Tên trên menu | Tác dụng |
|---|---|---|
| `/new` | Hội thoại mới | Mở một cuộc trò chuyện mới |
| `/reset` | Làm mới phiên | Xoá ngữ cảnh rồi bắt đầu lại từ đầu |
| `/stop` | Dừng lại | Dừng câu trả lời đang viết |

Trên bản web, `/new` và `/reset` đều mở một hội thoại mới.

Ngay dưới là **mười hai lệnh hệ thống** (xem mục sau), rồi tới **toàn bộ skill của brain đang chọn**.
Mỗi mục gọn trên một hàng. Cột `/lệnh` rộng bằng nhau nên tên và mô tả thẳng cột. Các nhóm (Câu lệnh, Cộng
sự, Quy trình, Kỹ năng) có tiêu đề nhỏ. Khi bạn gõ chữ để lọc, tiêu đề nhóm ẩn đi và nhãn nhóm chuyển
xuống cuối dòng.

Lệnh đã gõ vào ô nhập (ở đầu tin, hoặc tên một skill có thật ở giữa câu) được **tô màu cam**, để bạn
thấy ngay phần nào Naota sẽ hiểu là lệnh. Chữ đang gõ dở mà chưa khớp lệnh nào thì chưa tô.

Điều khiển menu:

- Gõ thêm vài chữ để lọc dần. Khớp theo slug được ưu tiên trước, rồi mới tới tên skill.
- **Mũi tên lên / xuống** để chọn dòng, **Enter** hoặc **Tab** để chốt, **Esc** để đóng menu. Bấm
  chuột vào một dòng cũng được.
- Chọn một **lệnh phiên**, hoặc một **lệnh hệ thống không cần nội dung đi kèm**, thì lệnh chạy ngay,
  không phải nhấn Enter. Riêng `/plan` và `/goal` cần bạn gõ thêm nội dung, nên chọn chúng chỉ điền
  sẵn `/plan ` hay `/goal ` vào ô.
- Chọn một **skill** thì `/slug ` được chèn vào **đúng chỗ con trỏ**, chữ đã gõ ở hai bên giữ nguyên.
  Bạn gõ tiếp rồi Enter để gửi.

Khi gửi một lệnh skill, Naota đổi câu đó thành lời nhắc: "Hãy dùng skill `<slug>` với yêu cầu: ... Nếu không có skill tên này thì cứ xử lý yêu cầu của tôi bình thường."

### Gọi skill ở giữa câu

Không phải lúc nào bạn cũng nghĩ ra skill trước rồi mới viết. Cứ viết yêu cầu trước, tới chỗ cần thì
gõ `/` ở chỗ đó. Ví dụ *"test sử dụng skill giữa khung chat `/notes`"* sẽ chạy skill `notes`, với yêu
cầu là **phần chữ còn lại**. Chữ đứng trước và sau lệnh đều được gộp vào yêu cầu, nên *"viết cho anh
`/notes` về cuộc họp"* thành yêu cầu "viết cho anh về cuộc họp".

Vài luật để khỏi bắt nhầm:

- Dấu `/` phải đứng **đầu câu, hoặc ngay sau một khoảng trắng**. Nhờ vậy `https://vd.com/notes` hay
  `3/4 cái bánh` không bị hiểu là lệnh.
- Ở giữa câu, tên lệnh phải là **một skill có thật** trong brain đang chọn. `/home/user/notes` hay
  `/khong-co-that` thì đi thẳng vào chat như chữ thường.
- Một câu có nhiều lệnh thì lấy lệnh **cuối cùng** (ý muốn mới nhất). Riêng lệnh đứng ngay đầu ô nhập
  luôn được ưu tiên hơn hết.
- **Ba lệnh phiên (`/new`, `/reset`, `/stop`) và mười hai lệnh hệ thống chỉ chạy khi đứng ở đầu ô
  nhập**, và menu cũng không gợi ý chúng ở giữa câu. Đang viết nửa câu mà lỡ bấm `/reset` rồi mất sạch
  ngữ cảnh thì hại nhiều hơn lợi. Skill nào tình cờ trùng tên với một lệnh hệ thống thì ở đầu ô nhập
  lệnh được ưu tiên, còn ở giữa câu skill vẫn gọi được như cũ.

Muốn biết thêm về skill thì đọc [Skills](06-skills.md).

### Lệnh hệ thống

Các lệnh này do **chính Naota xử lý**, không mượn lệnh có sẵn của Claude Code, nên chạy y như nhau dù
bạn dùng bộ não nào (Claude Code, ChatGPT, Grok, Antigravity hay một engine API). Kết quả hiện thành
một bong bóng có viền màu ngay trong khung chat. Bong bóng này chỉ nằm trên màn hình của bạn: không gửi
cho model, không lưu vào hội thoại.

| Lệnh | Tác dụng |
|---|---|
| `/help` | Liệt kê lệnh phiên và lệnh hệ thống |
| `/status` | Cho biết bộ não và model hội thoại này đang dùng (ghim riêng hay đi theo model chính), brain, số tin, mức ngữ cảnh lần gần nhất, đang trả lời hay không, và phiên bản |
| `/model` | Mở bảng chọn model. Gõ `/model tên-model` để đổi luôn: tên khớp đúng một model thì đổi ngay, khớp nhiều model thì Naota liệt kê ra cho bạn chọn chứ không đoán |
| `/brain` | Liệt kê các brain. Gõ `/brain tên` để chuyển (tên khớp nhiều brain thì Naota hỏi lại) |
| `/retry` | Gửi lại một lần nữa câu hỏi mới nhất của bạn |
| `/usage` | Token và chi phí Naota đo được hôm nay và từ trước tới nay, kèm số dư OpenRouter nếu có key |
| `/tasks` | Việc nền đang chạy, đang chờ bạn duyệt, bị kẹt, đang xếp hàng. Có cảnh báo nếu "Tự vận hành" đang tắt (khi đó việc chỉ nằm chờ) |
| `/compact` | Nén ngay một hội thoại dài, xem bên dưới |
| `/plan việc-cần-làm` | Một lượt chỉ đọc và đề xuất, chưa làm gì ra bên ngoài |
| `/memory` | Hiện mục lục bộ nhớ dài hạn của brain đang chọn, mỗi ghi nhớ bấm vào được |
| `/export` | Lưu hội thoại này xuống máy dưới dạng file markdown |
| `/goal mục-tiêu` | Naota tự làm tiếp cho tới khi đạt mục tiêu, xem bên dưới |

#### `/compact` - thu gọn hội thoại

Hội thoại càng dài thì mỗi lượt càng tốn token và càng dễ loãng ý. Naota vẫn tự nén khi vượt một ngưỡng
lớn; `/compact` cho bạn nén **ngay** mà không phải đợi. Cách nén tuỳ bộ não của hội thoại, và Naota luôn
nói đúng những gì nó đã làm:

- **Engine API** (OpenRouter, OpenAI, Claude API, Gemini, Groq): các tin cũ được gộp thành một bản tóm
  tắt, chỉ giữ nguyên hai lượt hỏi đáp gần nhất. Từ lượt sau, Naota gửi bản tóm tắt thay cho cả lịch
  sử.
- **Engine chạy bằng gói thuê bao** (Claude Code, ChatGPT/Codex, Grok): phần phình to nằm trong mạch mà
  engine tự giữ (kết quả công cụ, các vòng lặp bên trong), không nằm trong lịch sử Naota lưu. `/compact`
  bỏ mạch đó đi; lượt sau Naota mở mạch mới và nạp lại lịch sử đã lưu. Không có bước tóm tắt, vì gói
  thuê bao không có API key để gọi riêng một request tóm tắt.
- Hội thoại chưa tới 4 tin, hoặc bộ não không giữ mạch riêng (Antigravity dựng lại từ lịch sử mỗi lượt),
  thì Naota nói thẳng là chưa có gì để nén.
- Hội thoại đang trả lời thì bị từ chối, vì nén giữa chừng là đổi lịch sử ngay dưới chân một lượt đang
  đọc nó.

#### `/plan` - chỉ lên kế hoạch, chưa làm

Gõ `/plan dọn lại kho hàng cuối tháng`. Naota đọc dữ liệu cần thiết, đưa ra một kế hoạch ngắn (mục
tiêu, các bước, việc nào cần bạn duyệt, rủi ro) rồi hỏi bạn có muốn làm theo không. Trong lượt đó Naota
**chưa được** ghi file, gửi tin, đăng bài, tạo đơn, sửa quảng cáo, xếp việc nền hay đặt nhắc hẹn. Bạn
đồng ý ở tin sau thì Naota mới làm thật.

Mức chặn khác nhau theo bộ não, nói cho rõ: với **Claude Code, Grok và Antigravity**, lượt `/plan` chạy
ở mức quyền `suggest`, nên cổng công cụ chặn thật mọi hành động ra ngoài. Với **ChatGPT (Codex) và các
engine API**, hiện chỉ có lời dặn trong tin gửi đi, chưa có cổng chặn riêng cho từng lượt.

#### `/goal` - làm cho tới khi xong mục tiêu

Gõ `/goal mọi đơn hôm nay đã được đối soát xong`. Naota làm một vòng, tự kiểm bằng dữ liệu thật xem mục
tiêu đã đạt chưa. Chưa đạt thì Naota **tự gửi vòng kế tiếp**, bạn không phải nhắc. Mỗi vòng tự nhắc
hiện thành một dòng "Naota tự nhắc làm tiếp (vòng n/5)". Bấm vào dòng đó để xem vòng trước còn thiếu
gì; nút **Bỏ mục tiêu** ngay bên cạnh dừng được bất cứ lúc nào (dừng rồi thì nút mờ đi). Các dòng này
vẫn còn sau khi tải lại trang.

Naota chỉ đề xuất "xong hay chưa". **Có chạy tiếp hay không là do mã quyết định**, để một mục tiêu
không bao giờ đạt được không biến thành vòng lặp đốt token mãi. Vòng tự dừng khi:

- mục tiêu đã đạt;
- Naota báo **không làm tiếp được** vì thiếu quyền, thiếu công cụ, thiếu kết nối hay thiếu dữ liệu:
  dừng ngay ở vòng đó, nói rõ lý do và gợi ý cách gỡ, chứ không nhắc đi nhắc lại;
- đã chạy **5 vòng** mà vẫn chưa đạt;
- hai vòng liền báo phần còn thiếu y hệt nhau (không tiến lên được);
- Naota hỏi lại bạn một câu cần bạn quyết;
- một vòng bị lỗi, hoặc Naota không báo được mục tiêu đã đạt hay chưa;
- bạn bấm nút thùng rác trên thanh mục tiêu, hoặc gõ `/goal clear`.

Dừng vì một trong các lý do trên thì mục tiêu tự tắt, và câu báo luôn kèm việc bạn có thể làm tiếp (gỡ
chỗ thiếu rồi gõ `/goal` lại). Khác với `/plan`, `/goal` làm việc thật (trong đúng quyền bạn đã cho
Naota), nên hãy viết mục tiêu cụ thể và kiểm được.

**Thanh mục tiêu.** Khi có mục tiêu, một thanh hiện ngay trên khung nhập, ở mọi khung chat. Thanh gồm
biểu tượng, chữ mục tiêu, đồng hồ đếm thời gian đã chạy, rồi ba nút: **xoá**, **tạm dừng / chạy tiếp**
và **mũi tên** mở chi tiết (đủ chữ mục tiêu, đang ở vòng mấy trên năm, phần còn thiếu). Có nhiều mục tiêu
(mỗi hội thoại một cái) thì **ô số** ở đầu thanh cho biết có bao nhiêu. Bấm ô số để xổ danh sách, bấm một
dòng để mở đúng hội thoại của mục tiêu đó.

- **Gõ thêm giữa chừng không làm mục tiêu dừng.** Tin bạn gõ khi mục tiêu đang chạy được gộp vào mục
  tiêu. Vòng đang chạy đọc nó ở bước kế tiếp, và các vòng sau đều mang theo nó, nên bạn chỉnh hay mở
  rộng mục tiêu được ngay khi Naota đang làm. Mỗi tin như vậy cho mục tiêu thêm một vòng (tối đa 10
  vòng). Nếu vòng đang chạy chưa kịp đọc tin của bạn mà đã báo đạt, Naota vẫn chạy thêm một vòng để
  làm theo tin đó.
- **Tạm dừng chứ không tắt.** Bấm Dừng của khung chat thì mục tiêu chỉ tạm dừng (đồng hồ đứng lại). Bấm
  chạy tiếp trên thanh là Naota đi vòng sau.
- **Sang hội thoại khác.** Mục tiêu không mất mà đứng chờ. Nó chỉ chạy tiếp khi hội thoại của nó đang
  mở, vì vòng tự động là trình duyệt gửi tin vào khung chat bạn đang xem. Mở lại hội thoại đó là nó đi
  tiếp.
- **Tải lại trang.** Mục tiêu vẫn nằm trên thanh, ở trạng thái tạm dừng; bấm chạy tiếp là đi vòng sau.
  Trần 5 vòng vẫn giữ.

#### Trên Telegram

Telegram đã có sẵn `/status`, `/model`, `/brain`, `/retry`, `/skills`, `/agents`, `/workflows`,
`/reset`, `/stop` từ trước. Nay có thêm `/usage`, `/tasks`, `/memory` và `/plan việc-cần-làm`, chạy như
trên web và trả lời bằng chữ thường. Trên Telegram, `/plan` chỉ có lời dặn (hub chưa có cổng chặn);
`/compact`, `/goal`, `/export` chỉ có trên web.

## Khi Naota hỏi lại bằng nút bấm

Khi phải đoán một tham số mà đoán sai sẽ hại (kỳ thời gian, shop nào, kênh nào), Naota hỏi lại và gắn
một hàng nút ngay dưới bong bóng trả lời:

- Một dòng câu hỏi, có thể có nhãn chủ đề ngắn ở đầu.
- Tối đa **4 nút** lựa chọn, cộng thêm nút **"Trả lời khác…"**.
- Bấm một nút là gửi **đúng chữ trên nút** đi như tin của bạn. Bấm "Trả lời khác…" thì không gửi gì, chỉ đưa
  con trỏ về ô gõ để bạn tự viết.
- Nhãn dài quá 40 ký tự bị cắt bớt và có dấu "…" ở cuối. Nút hiện chữ nào thì gửi đúng chữ đó, không
  bao giờ khác.

Chỉ hàng nút **mới nhất** là bấm được. Khi bạn trả lời (bấm nút hay gõ tay), mọi hàng nút cũ bị khoá
lại, cuộn ngược lên bấm cũng không có tác dụng. Naota luôn viết câu hỏi thành lời trong câu trả lời,
nên bạn gõ tay được mà không cần nút.

## Đính kèm file khi chat

Bạn có thể đưa file hay ảnh vào tin nhắn để Naota đọc. Có ba cách:

1. Bấm nút **kẹp giấy** (cạnh nút mic) rồi chọn file. Chọn được nhiều file.
2. **Kéo thả** file từ máy vào cửa sổ Naota (một lớp phủ hiện ra chỉ chỗ thả).
3. **Dán** thẳng bằng Ctrl + V.

Dán có mẹo riêng. Dán **ảnh** thì ảnh thành file đính kèm như thường. Dán **văn bản** tới **12.000 ký tự
và 150 dòng** thì chữ vào thẳng ô chat để bạn xem và sửa trước khi gửi. Đoạn dài hơn một trong hai
ngưỡng đó sẽ mở hộp **Xem trước đoạn dán** (cuộn đọc được toàn văn) với ba nút: **Dán vào chat**,
**Đính kèm .txt** hoặc **Thôi**. Chọn đính kèm thì Naota vẫn đọc trọn, còn màn hình chỉ hiện một thẻ
gọn. Luật này áp cho ô chat chính và ô chat Nhóm; dán vào các ô nhập khác thì vẫn ra chữ bình thường.

File hiện thành thẻ nhỏ phía trên thanh nhập. Chờ thẻ báo tải xong, rồi gõ hoặc nói yêu cầu và gửi như
thường. Bấm dấu ✕ trên thẻ để bỏ file khỏi tin nhắn.

Điều quan trọng về cách Naota xử lý file:

- **Mặc định là chỉ đọc.** Naota đọc nội dung file (ảnh thì xem và mô tả) rồi trả lời, **không** tự lưu
  vào đâu. Nhãn trên lớp phủ kéo thả ghi "Thả file xuống đây → cất vào Sources" là chữ cũ; thật ra Naota
  chỉ đọc.
- **Chỉ lưu khi bạn nói rõ.** Muốn Naota cất file vào bộ nhớ (Second Brain) thì nói rõ trong tin nhắn,
  ví dụ "lưu vào source", "ingest cái này", hay "ghi vào second brain". Khi đó Naota mới đổi file thành
  ghi chú và lưu vào thư mục Sources của vault. Xem thêm
  [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md) và
  [Quản lý tệp tin](05-quan-ly-tep-tin.md).

## Thẻ "đang mở": file đang sửa tự động thành đầu vào cho cuộc trò chuyện

Ngoài thẻ file đính kèm còn một loại thẻ nữa. Khi bạn mở một file văn bản trong trình sửa (xem
[Quản lý tệp tin](05-quan-ly-tep-tin.md)), Naota tự ghim file đó vào khung chat thành một thẻ màu cam ghi
"đang mở, bấm vào để sửa tiếp".

Thẻ này khác thẻ đính kèm ở hai điểm. Chỉ có **một** thẻ ghim (mở file khác thì thẻ đổi theo). Và thẻ
**không mất sau khi gửi**, vì file đó là đầu vào của cả cuộc trò chuyện chứ không phải thứ gửi kèm một
lần. Nhờ vậy, bạn nói "dọn lại phần quá hạn" hay "viết thêm phần kết" mà không cần nhắc tên file, Naota
vẫn biết bạn đang nói về file nào và ghi thẳng vào đó.

Thẻ ghim còn là **lối quay lại**: bấm vào thẻ là file mở lại trong trình sửa, đúng chỗ đang làm dở. Nếu
file đang mở sẵn thì Naota chỉ đưa bạn về đó, không nạp lại, nên chữ chưa lưu vẫn còn. Bấm **✕** trên
thẻ để bỏ ghim.

## Naota hiện ảnh, file và artifact trong câu trả lời

Chiều ngược lại cũng được: Naota đưa thẳng ảnh và file trong brain vào câu trả lời.

- **Ảnh:** Naota viết `![mô tả](attachments/ten-anh.png)`, và dashboard vẽ ảnh thật trong bong bóng
  chat. Bấm vào ảnh là mở đúng chỗ của file đó trong trang **Tài liệu**.
- **File khác** (pdf, docx, xlsx...): Naota viết link markdown; bấm vào thì file mở trong trang Tài
  liệu.
- **Đường dẫn trong dấu nháy ngược**, kiểu `Naota/loops/bao-cao-sang.md`, cũng tự thành link mở file.
- **Wikilink** `[[Tên note]]` thành link kiểu Wikipedia. Bấm vào là Naota đi tìm đúng note đó trong
  vault rồi mở ra.
- Ảnh **không tải được nữa** (đã hết hạn trong vùng cache, bị xoá tay hay đổi tên) hiện thành một ô xám
  ghi **"Ảnh đã hết hạn"** thay cho icon ảnh vỡ. Thư mục `attachments/` và `inbox/` của brain là vùng
  cache: file quá 30 ngày, hoặc khi chạm trần 300MB, sẽ bị dọn.

### Khối artifact

Nội dung dài, hoặc nội dung để xem bằng mắt, không đổ tràn ra khung chat mà được gom thành một **thẻ
artifact** gọn:

| Loại | Chữ trên thẻ | Khi nào thành artifact |
|---|---|---|
| Trang HTML | Trang web HTML | Khối ```` ```html ````, hoặc nội dung mở đầu bằng `<!doctype html>` / `<html>` |
| Ảnh SVG | Hình SVG | Khối ```` ```svg ````, hoặc mở đầu bằng `<svg` |
| Sơ đồ mermaid | Hình sơ đồ | Viết trong khối ```` ```mermaid ```` |
| Mã nguồn dài | Đoạn mã + tên ngôn ngữ | Khối code dài từ 24 dòng, hoặc từ 800 ký tự trở lên |

Thẻ ghi thêm số dòng và chữ "bấm để mở xem"; bên phải có nút **Mở xem ▸**. Bấm vào thẻ thì một panel mở ra ở
bên phải màn hình, gồm:

- Có hai tab **Xem thử** và **Mã gốc**. Nếu mã nguồn dài thì chỉ còn tab mã nguồn.
- Nút **⧉** để copy mã nguồn, nút **⇩** để tải về thành file, nút **✕** để đóng panel.
- Nhấn **Esc** cũng đóng được panel.
- Sơ đồ và ảnh SVG **phóng to và kéo được**: lăn chuột hoặc chụm hai ngón để phóng to thu nhỏ; giữ chuột
  hoặc giữ một ngón để kéo; chạm đúp để phóng to nhanh hoặc về lại vừa khung. Góc dưới có nút **−**,
  **+** và **Vừa màn hình**. Ảnh mở trong trình sửa cũng làm được y vậy.

Sơ đồ mermaid cần tải thư viện vẽ từ mạng. Máy đang offline thì panel báo không tải được thư viện và
hiện thẳng mã nguồn. Khối ```` ```dataview ```` và ```` ```tasks ```` không thành artifact mà chạy ra
bảng kết quả, xem [Task & Dataview trong note](19-task-va-dataview.md).

## Nhờ Naota tạo ảnh mới

Naota tạo được ảnh ngay trong chat bằng chính **gói ChatGPT bạn đã đăng nhập** (OAuth), không phải mua
thêm OpenAI API key. Cứ nói bằng lời, ví dụ "tạo cho anh ảnh chai nước mắm đặt trên bàn gỗ, nền tối,
ảnh ngang".

Phía sau, Naota gọi tool `naota_generate_image` (của plugin đi kèm app `image-chatgpt`) với ba tham số:

| Tham số | Nhận gì | Mặc định |
|---|---|---|
| `prompt` | Bắt buộc. Tả bức ảnh, tả càng rõ thì càng tốt | không có |
| `aspect_ratio` | Chọn `square` (1024x1024), `landscape` (1536x1024) hoặc `portrait` (1024x1536) | `square` |
| `quality` | Chọn `low`, `medium` hoặc `high` | `medium` |

Ảnh tạo ra được lưu vào thư mục `attachments/` của brain đang chọn, rồi Naota chèn ngay
`![...](attachments/...)` vào câu trả lời để bạn xem tại chỗ. `attachments/` là vùng cache, hết hạn sau
30 ngày, nên ảnh nào muốn giữ lâu thì chép sang thư mục khác trong brain.

Vài điều cần biết:

- **Phải kết nối ChatGPT trước.** Chưa kết nối thì tool trả lời thẳng "Chưa kết nối ChatGPT (OAuth)."
  kèm hướng dẫn vào trang **Models** để đăng nhập ChatGPT. Xem [Models & engine](10-models-va-engine.md).
- Tạo ảnh là thao tác ở mức `safe` (ghi file và tiêu hạn mức), nên việc nền đang chạy ở chế độ chỉ đọc
  sẽ không tự tạo ảnh được.
- Ảnh do AI tạo luôn mang dấu nguồn gốc (Content Credentials). Thẻ **Cài đặt → Giao diện và bộ não → Dấu
  cho biết ảnh do AI làm** ghi "Luôn giữ" và không có nút gỡ dấu, vì Luật 134/2025 (Điều 7 và Điều 11) cấm gỡ
  dấu này. Xem thêm ở [Bắt đầu](01-bat-dau-thiet-lap.md).
- Ngoài chat, còn gọi thẳng được qua `POST /image/generate` với các trường `prompt`, `aspect_ratio`,
  `quality`, `brain`.

## Tóm tắt video YouTube

Dán link video vào ô chat rồi nói bạn cần gì, ví dụ "tóm tắt video này giúp mình" hay "video này có nói
gì về giá không". Naota đọc **phụ đề** của video rồi trả lời theo đúng lời nói trong video, kèm mốc thời
gian cho từng ý chính.

Mọi kiểu link đều nhận: `youtube.com/watch?v=...`, `youtu.be/...`, Shorts, link phát trực tiếp, link có
kèm danh sách phát hay mốc thời gian, và cả link nằm lẫn trong câu bạn gõ.

Phía sau, Naota gọi tool `naota_youtube_read` (của plugin đi kèm app `youtube-read`). Đây là thao tác
**chỉ đọc**, nên việc nền ở chế độ chỉ đọc cũng tóm tắt được video. Tool chạy trên **mọi engine**, kể cả
sáu engine API vốn không tự mở được trang web.

Vài điều cần biết:

- **Video không có phụ đề thì không tóm tắt được.** Naota sẽ nói thẳng như vậy, không đoán nội dung theo
  tiêu đề. Phần lớn video tiếng Việt và tiếng Anh có phụ đề do máy nghe, nhưng video vừa đăng vài phút
  thì phụ đề có thể chưa làm xong.
- **Video riêng tư, giới hạn tuổi hay chặn theo vùng** cũng không đọc được, và Naota nói rõ là lý do nào.
- **Câu "YouTube nghi máy chủ này là robot" không phải lỗi ở video của bạn.** Gốc của chuyện này là **uy
  tín của địa chỉ IP**: YouTube đánh dấu các dải IP của nhà cung cấp máy chủ, nên cùng một video mở ở
  nhà thì được mà chạy trên VPS thì bị hỏi. Naota tự thử lần lượt tám kiểu trình phát rồi mới nhờ tới
  yt-dlp, nên phần lớn trường hợp tự qua được. Thấy câu đó nghĩa là cả chín đường đều bị từ chối.
  - Thử lại sau vài phút thường là được, vì YouTube siết theo từng đợt.
  - Lặp đi lặp lại nhiều lần thì IP máy chủ đang bị đánh dấu nặng. Cách dứt điểm là đặt biến môi trường
    `NAOTA_YOUTUBE_PROXY` trỏ tới một proxy dân cư rồi khởi động lại, xem
    [Cấu hình .env](16-cau-hinh-env.md). Chỉ lưu lượng YouTube đi qua proxy đó.
- **Muốn biết đường nào hỏng** thì chạy ngay trên máy chủ:
  ```
  python server/youtube_read.py <link video>
  ```
  Lệnh này thử từng đường một rồi in ra bảng: đường nào được, đường nào hỏng, YouTube trả lý do gì,
  yt-dlp đã cài chưa. Chạy một lần là biết bệnh, khỏi đoán.
- **Video dài bị cắt bớt.** Mỗi lần đọc lấy tối đa chừng 40 nghìn ký tự lời nói (đủ cho video 60-90
  phút). Dài hơn thì Naota báo đã đọc tới phút thứ mấy; bạn bảo "đọc tiếp" là nó đọc đoạn sau.
- **Muốn phụ đề tiếng khác** thì nói ra, ví dụ "đọc bản tiếng Anh". Mặc định Naota ưu tiên phụ đề theo
  ngôn ngữ giao diện, sau đó tới tiếng Anh. Naota luôn chọn bản do người làm trước bản máy nghe, vì bản
  người làm có dấu câu nên tóm tắt chuẩn hơn.
- Bản chép lời do máy nghe hay sai tên riêng và con số. Số liệu quan trọng thì nên mở video kiểm lại ở
  đúng mốc thời gian Naota dẫn.

## Các nút nằm dưới từng tin nhắn

Rê chuột vào một tin nhắn (của bạn hay của Naota đều được) thì một hàng nút nhỏ hiện ra bên dưới. Trên
điện thoại thì **chạm** vào tin để hiện hàng nút.

| Nút | Chữ hiện khi rê chuột | Tác dụng |
|---|---|---|
| Giờ gửi | Ngày giờ đầy đủ, ví dụ "Thứ tư, 29/07/2026 14:05" | Chỉ để xem |
| ↺ | "Tua lại từ câu này" | Chỉ có ở tin của bạn. Hỏi xác nhận, rồi **xoá câu này và mọi thứ bên dưới**, đưa câu hỏi về ô nhập để sửa hay gửi lại. Hội thoại đi tiếp từ đó như thể các lượt bị xoá chưa từng có |
| ⧉ | "Chép nội dung" | Copy cả tin nhắn; nút đổi thành "✓ Đã chép" trong giây lát |
| Đinh ghim | "Ghim lên mục lục" | Chỉ có ở câu trả lời của Naota. Ghim câu trả lời vào **mục lục** của cuộc trò chuyện (dải mốc bên phải, hay nút ≡ trên điện thoại). Câu đó đứng đúng chỗ của nó giữa các câu hỏi, có dấu ghim thay cho số thứ tự, bấm vào là nhảy tới. Bấm lần nữa để bỏ ghim. Câu đã ghim luôn hiện hàng nút, với đinh ghim màu cam |
| Loa | "Đọc to lên" | Chỉ có ở câu trả lời của Naota. Đọc to câu trả lời đó, kể cả khi không trong cuộc gọi. Đang đọc thì nút thành ô vuông "Ngưng đọc", bấm vào là dừng |

Mấy điều hay gặp:

- Đang chạy một lượt thì nút ↺ mờ đi và không bấm được. Bấm Dừng trước rồi mới tua lại.
- Tua lại là xoá thật, cả trên máy chủ (nhấn F5 vẫn mất) lẫn trong trí nhớ của bộ não đang chat: lượt
  sau Naota chỉ còn biết phần phía trên. Không hoàn tác được, nên Naota hỏi lại trước khi xoá.
- Muốn hỏi lại nguyên văn một câu: tua lại rồi bấm gửi luôn.
- Tin chỉ có ảnh mà không có chữ thì không có nút ↺ (không có chữ để đưa về ô nhập).
- Tin lưu từ trước khi có mốc giờ thì phần giờ được ẩn đi, không lấy giờ hiện tại điền vào.
- Tin **dài** của bạn (hơn 10 dòng hoặc hơn 900 ký tự) được thu gọn, có nút **Xem thêm** / **Thu gọn**
  để mở ra và gập lại.
- Khối code nào cũng có một nút **⧉ Copy** riêng ở góc.
- Câu trả lời đang chạy chưa có nút ghim; nút hiện ra ngay khi câu trả lời được lưu. Ghim được lưu trên
  máy chủ, nên mở cuộc trò chuyện ở máy khác vẫn còn. Tua lại xoá câu trả lời thì ghim của nó mất theo.
- Dòng nhỏ dưới câu trả lời chỉ còn engine, model và chế độ ngữ cảnh. Số token đã được bỏ khỏi khung
  chat; muốn xem thì vào **Cài đặt → Mức dùng**.
- Bạn đang cuộn lên đọc lại mà Naota trả lời tiếp thì khung chat KHÔNG tự nhảy xuống. Một nút
  **↓ Có tin mới** hiện ở đáy để bạn bấm xuống khi sẵn sàng.

## Chọn model, chỉnh Effort và badge engine

Ngay dưới ô gõ là một hàng nút, gồm ba thứ xếp cạnh nhau:

- **Chip model:** hiện tên rút gọn của nhà cung cấp và model đang dùng. Bấm vào thì mở bảng chọn gồm ô
  **Tìm model...** và danh sách nhà cung cấp; mỗi nhà cung cấp mở ra danh sách model của nó. Nhà cung cấp
  chưa cấu hình có ổ khoá 🔒 kèm dòng "+ Vào trang Chọn Models thêm API key là dùng được".
- **Chip Mức nghĩ** (độ sâu suy nghĩ): tách khỏi chip model vì hay đổi hơn. Bấm vào thì mở thanh trượt sáu
  nấc **Không nghĩ / Nhẹ / Vừa / Kỹ / Rất kỹ / Kỹ nhất**. Đầu trái ghi "Nhanh hơn", đầu
  phải ghi "Kỹ hơn", chữ "Nên dùng" nằm dưới Vừa. Kéo bằng chuột, hoặc dùng phím mũi tên, Home,
  End. Model Antigravity đã có sẵn mức trong tên (vd. `-high`) thì thanh trượt bị khoá.
- **Tia sét Fast mode:** bấm để bật, tia sét chuyển màu cam; bấm lần nữa để tắt. Không có chữ bật tắt;
  rê chuột vào sẽ thấy "Fast mode" kèm ghi chú chi phí của bộ não đang chọn. Bộ não hay model không hỗ
  trợ thì tia sét mờ đi.

  | Bộ não | Fast mode có tác dụng gì | Ghi chú |
  |---|---|---|
  | Claude Code | Bật chế độ nhanh của Claude Code | Chỉ có ở Opus 5.5, Opus 5, Opus 4.8; tính vào usage credits, giá gấp đôi |
  | Anthropic API | Gửi kèm `speed: "fast"` | Chỉ có ở Opus 5.5, Opus 5, Opus 4.8 |
  | ChatGPT (Codex) | Chạy ở tier Fast (`priority`) | Tắt tia sét là ép về tốc độ thường, kể cả khi model hay cấu hình Codex mặc định đang để Fast |
  | OpenAI API | Gửi kèm `service_tier: "fast"` | |
  | OpenRouter, Gemini | `service_tier: "priority"` | Gemini chỉ cho tài khoản Tier 2/3 |
  | Grok, Antigravity, Groq, DeepSeek, Ollama | Không hỗ trợ | Tia sét bị mờ |

  Nếu nhà cung cấp từ chối Fast mode (tài khoản không đủ điều kiện, vượt giới hạn) thì Naota tự gửi lại ở
  tốc độ thường, lượt chat không hỏng. Rê chuột vào tia sét sẽ thấy dòng báo lý do. Việc chạy nền (loop,
  nhắc hẹn, Kanban, nhóm) luôn chạy ở tốc độ thường.

Badge cạnh chữ **TRÒ CHUYỆN** (và ở góc phải trang Trò chuyện) hiện engine và model **thật** của lượt vừa
chạy. Thông tin lấy từ server, không phải do model tự khai. Badge khác với điều bạn nghĩ thì hãy tin
badge.

Trên điện thoại, chip model nằm trong khung nhập, cạnh chip Mức nghĩ, giống hệt máy tính; bảng chọn mở
ngay phía trên khung nhập.

### Ghim một thư mục làm việc

Mục **Ghim thư mục làm việc** trong menu **＋** cho một hội thoại làm việc ngay bên trong một thư mục, ví
dụ thư mục của một dự án code. Danh sách mở ra gồm các thư mục trong brain, có ô tìm. Dòng cuối **Chọn
thư mục khác...** dùng để chọn thư mục nằm ngoài brain.

- Ghim xong thì cạnh tia sét hiện chip 📁 kèm tên thư mục. Rê chuột thấy đường dẫn đầy đủ; bấm vào để đổi
  thư mục hoặc **Bỏ ghim**.
- Ghim theo **từng hội thoại**: hội thoại mới vẫn bắt đầu trong brain như thường. Ghim khi khung chat còn
  trống thì thư mục đi theo hội thoại ngay từ tin đầu tiên.
- Bộ não CLI (Claude Code, ChatGPT qua Codex, Grok Build, Antigravity) chạy lệnh ngay trong thư mục đó.
  Bộ não API đọc sửa file qua công cụ của brain, nên làm được với thư mục **trong** brain; thư mục ngoài
  brain thì chỉ bộ não CLI làm được.
- Trang Viết code dùng chung chip này, thay cho nút chọn thư mục riêng ngày trước. Các chip nhánh, worktree,
  điểm hồi và mức quyền vẫn nằm ở trang Viết code.

## Naota trình bày câu trả lời ra sao

Trên khung chat web, câu trả lời được viết cho **mắt đọc**, không phải cho tai nghe:

- Đoạn ngắn 2-4 câu rồi xuống dòng, thay cho những khối văn liền mạch.
- Từ 3 ý trở lên thì dùng gạch đầu dòng.
- **Đậm** con số, tên riêng và kết luận, tức là những gì bạn lướt mắt tìm.
- Câu trả lời dài có nhiều phần rõ ràng thì mỗi phần có một tiêu đề.
- Dùng bảng khi so cùng một bộ trường giữa nhiều mục, ví dụ doanh thu của ba kênh theo tuần.

Trước kia Naota được dặn viết văn xuôi trơn, vì Naota hay được dùng bằng **giọng nói**. Giờ không phải
đánh đổi nữa: giọng đọc **tự bỏ markdown** (tiêu đề, in đậm, gạch đầu dòng, link, khối mã) trước khi đọc
thành tiếng, nên trình bày đẹp cho mắt không làm giọng đọc vấp.

Câu hỏi ngắn vẫn được trả lời bằng một câu. Trình bày là để dễ đọc, không phải để câu nào cũng trông như
một bản báo cáo.

Các kênh chỉ có chữ thì chặt hơn, vì tự chúng không vẽ được. **Telegram** và **Zalo** không có bảng
markdown. **Terminal** (terminal) thì không có bảng, không có ảnh chèn, không có link markdown. Cả ba vẫn dùng gạch
đầu dòng bình thường. Xem [Telegram](11-telegram.md) và [CLI trong terminal](24-cli-terminal.md).

> Nếu Naota vẫn trả lời bằng văn xuôi dài: nhiều khả năng bộ nhớ dài hạn của brain còn một ký ức cũ kiểu
> "không thích bảng markdown, thích văn nói ngắn" từ hồi bạn dùng bằng giọng nói, và ký ức đó được nạp
> vào **mọi** lượt chat. Mở `memory/MEMORY.md` trong trang **Tài liệu**, tìm dòng nói về cách trả lời, rồi
> xoá dòng đó cùng file tương ứng trong `memory/facts/`. Xem
> [Second Brain, bộ nhớ & wiki](13-second-brain-bo-nho-wiki.md).

## Cài đặt Giọng nói

Mọi thứ về giọng nằm ở **Cài đặt → Giọng nói**. Trang này chỉ còn một thẻ. Ô nào cũng tự lưu ngay khi bạn
đổi, không có nút Lưu.

Thẻ có hai phần:

- **Dòng "Đang dùng: ..."**: đường gọi đang chạy là **ChatGPT Live**, **Live (tên hãng)** bằng API key,
  hay **Cơ bản** (đường Cơ bản). Ở đường Cơ bản, dòng này còn nói bộ não nào đang trả lời nhanh, ví dụ "Antigravity CLI (gói Google) đang
  trả lời nhanh."
- **Giọng Naota**: danh sách giọng đổi theo đường gọi, xem bên dưới.

Khi Naota phải lùi xuống một đường thấp hơn, dòng "Đang dùng" nói vì sao và cần làm gì. Ví dụ: nối
ChatGPT ở trang **Models**, cài Codex CLI, hoặc nâng Codex CLI lên bản 0.153 trở lên.

### Giọng Naota

Danh sách giọng tuỳ theo đường gọi:

- **ChatGPT Live**: 9 giọng gồm juniper (mặc định), maple, spruce, ember, vale, breeze, arbor, sol,
  cove. **▶ Nghe thử** nhờ ChatGPT đọc một câu ngắn bằng gói ChatGPT của bạn. Lần đầu của mỗi
  giọng chờ vài giây và tính vào lượt gọi của gói như một cuộc gọi rất ngắn. Trình duyệt giữ lại câu
  đó, nên nghe lại không tốn nữa. Chưa nối ChatGPT thì Naota nói cần nối ở đâu.
- **Live qua API key**: dùng giọng của hãng đang chọn, không có nút nghe thử.
- **Cơ bản** (đường Cơ bản): 7 giọng Edge miễn phí là Emma (mặc định), Hoài My, Nam Minh, Ava, Andrew, Brian, William.
  Có OpenAI API key ở trang **Models** thì có thêm 11 giọng OpenAI (alloy, ash, ballad, coral, echo,
  fable, nova, onyx, sage, shimmer, verse). Từ 6/1/2027 OpenAI bỏ fable, nova, onyx; Naota đọc bằng
  ballad, coral, cedar thay ba giọng này. Cuối danh sách là **Giọng của bạn** (ElevenLabs). **▶ Nghe
  thử giọng** đọc một câu mẫu.

Chọn giọng cũng là chọn nhà cung cấp (Edge, OpenAI hay ElevenLabs). Giọng Edge được lưu cả trên máy
chủ, nên chọn trên máy tính thì điện thoại, và ghi chú giọng nói gửi qua Telegram, Zalo, cũng dùng đúng
giọng đó. Tốc độ đọc thì vẫn lưu riêng trên từng thiết bị.

**Giọng nam hay nữ, và giọng nào nói lúc nào.** Mỗi giọng trong danh sách ghi rõ Nữ hay Nam, xếp thành hai
nhóm Nhóm giọng nữ và Nhóm giọng nam. Đầu thẻ ghi bằng chữ bạn sẽ nghe thấy gì: "Bấm mic là gọi qua ChatGPT Live, giọng: Juniper · Nữ" và "Câu trả lời được đọc bằng giọng: Hoài My · Nữ".

- Ở đường **ChatGPT Live** hay **Live qua API key**, thẻ có hai ô riêng: **Giọng khi gọi** (giọng của
  cuộc gọi) và **Giọng đọc câu trả lời** (đọc tin trong khung chat và ghi chú giọng nói). Đổi ô dưới
  không làm đổi giọng cuộc gọi.
- Hai ô khác giới (ví dụ gọi bằng giọng nam, đọc bằng giọng nữ) thì thẻ hiện cảnh báo vàng kèm nút
  **Gọi bằng giọng ...**, chạm một lần là đổi giọng gọi sang cùng giới.
- Vừa lưu xong thì dòng **Đã lưu** hiện ra ngay bên dưới ô vừa sửa.

Giọng trả phí gặp lỗi (hết hạn mức, sai key, mất mạng) thì Naota báo lỗi để bạn thử lại hoặc chọn giọng
khác. Naota không tự đổi giọng.

Giọng Edge miễn phí lỡ im thì Naota đọc bằng giọng khác cùng giới, một phút sau thử lại giọng bạn chọn.

### Cài sâu hơn

- **Cách gọi:** **Tự động (khuyên dùng)**, **ChatGPT Live**, **Live qua API key** hoặc **Cơ bản** (đường Cơ bản). Tự
  động thử lần lượt ChatGPT Live, Live bằng API key, rồi Cơ bản. Chọn tay một đường chưa chạy được thì
  Naota dùng đường kế tiếp và nói lý do ở dòng "Đang dùng".
- **Model trả lời nhanh:** **Tự chọn** (mặc định, có ghi kèm bộ não đang dùng), **Model chính (như gõ
  chữ)**, hoặc một bộ não cụ thể. Bộ não chưa cài hay chưa có key thì ghi "(chưa dùng được)". Ô này (cùng ô
  **Model** của nó) chỉ hiện khi cuộc gọi chạy ở đường Cơ bản, kể cả khi Tự động phải lùi xuống Cơ bản;
  xem mục **Trả lời nhanh và đường Cơ bản**. Gọi bằng ChatGPT Live hay Live bằng API key thì model Live tự
  nghe, tự trả lời, nên ô này ẩn đi.
- **Mô hình:** model của bộ não đang dùng, ví dụ `gemini-3.8-flash-low` cho Antigravity hay `haiku` cho
  Claude Code. Mặc định là model của hãng. Mỗi bộ não nhớ model riêng, nên đổi qua lại giữa các bộ não
  không bị lẫn tên model. Ô này ẩn khi chọn Model chính.
- **Đọc nhanh hay chậm:** từ 0,85× tới 1,45×, mặc định 1,10×. Chỉ hiện ở đường Cơ bản.
- **API key ElevenLabs** và **Voice ID** (lấy ở ElevenLabs → Voices): chỉ hiện khi bạn chọn giọng
  ElevenLabs. Để trống ô key là giữ key đã lưu.

Giọng OpenAI lấy OpenAI API key ở trang **Models**. Trang giọng nói đã bỏ ô nhập key OpenAI.

### ChatGPT Live: gọi Naota bằng gói ChatGPT

**ChatGPT Live** dùng gói ChatGPT bạn đã nối ở trang **Models**, không cần API key. Khi gói ChatGPT đã
nối và máy có Codex CLI bản 0.153 trở lên, Naota tự chọn đường này, bạn không phải chọn gì.

- Bấm mic là bắt đầu nói chuyện. Naota nghe liên tục, đáp lại sau chưa tới một giây, và bạn chen ngang
  lúc nào cũng được.
- Nói chuyện thường thì Naota đáp ngay. Câu cần dữ liệu thật hay cần làm việc (doanh thu, lịch, email,
  file, mở trang) thì Naota nói một câu đệm kiểu "để xem nhé", giao cho bộ não chính bạn đã chọn (Claude
  hay bộ khác) làm với đủ MCP và tool, rồi đọc phần tóm tắt. Bản đầy đủ (có bảng) hiện thành bong bóng
  trong khung chat. Lời Naota đọc tóm tắt không hiện thêm thành bong bóng thứ hai.
- Đang làm mà bạn nói thêm kiểu "ok, xong thì báo anh nhé" thì Naota không làm lại từ đầu. Câu có ý mới
  (ví dụ "thêm cả số đơn huỷ nữa") được làm tiếp ngay sau việc đang chạy.
- Đổi giọng ở ô **Giọng Naota** (9 giọng, xem ở trên).
- Âm thanh đi thẳng từ trình duyệt tới OpenAI, nên chạy được cả khi Naota nằm trên VPS.
- Mỗi cuộc gọi được trừ vào hạn mức của gói ChatGPT bạn đang dùng.
- Đang gọi thì Naota không tự đổi sang đường khác (giọng khác). Lỡ nối lại không được, Naota thử thêm
  một lần. Vẫn không được thì báo một dòng và chờ; bạn nói lại là Naota thử tiếp.

### Live bằng API key

Chưa có ChatGPT Live thì Naota dùng **Gemini Live**, **OpenAI Realtime** hoặc **OpenAI GPT-Live**, bằng
API key Gemini hay OpenAI bạn đã dán ở trang **Models**. Giọng có cảm xúc, ngắt lời tự nhiên, và bản chữ
của cả hai bên hiện trong khung chat. Khi cần dữ liệu thật, model giao cho bộ não chính chạy nền rồi vẫn
nói chuyện tiếp; có kết quả thì kể lại (riêng Gemini dòng 3.1 thì im lặng chờ, vì Google chưa hỗ trợ
việc nền).

### Trả lời nhanh và đường Cơ bản

Đường Cơ bản nghe bằng trình duyệt và đọc bằng giọng bạn chọn. Câu nói thường được một bộ não giọng trả
lời nhanh trong 1 tới 2 giây ("làn nhanh"). Naota tự lấy bộ não đầu tiên sẵn sàng trong các gói bạn đã
đăng nhập. Thứ tự dò là Antigravity CLI trước, rồi tới ChatGPT (qua Codex), Claude Code, cuối cùng là
Grok Build.

Không có cái nào thì lượt nói đi thẳng tới bộ não chính. Câu cần số liệu, file hay việc vẫn được giao
cho bộ não chính, tất cả trong cùng một hội thoại. Muốn tự chọn thì đổi ô **Model trả lời nhanh** ở
**Nâng cao**. Bộ não bạn đã chọn ở bản cũ vẫn được giữ.

### Tai nghe lại: câu tiếng Việt có chen tiếng Anh

Ở đường Cơ bản, trình duyệt chỉ nghe được một thứ tiếng, nên câu như "Mở dashboard Facebook ads" hay bị
chép thành "Mở double Facebook add". **Tai nghe lại** là một model nghe được nhiều thứ tiếng, nghe lại
chính âm thanh câu bạn vừa nói rồi mới chốt chữ vào bong bóng. Trong lúc bạn nói, chữ tạm của trình
duyệt vẫn hiện ngay.

- Naota luôn tự chọn tai, bạn không phải cài gì. Tai của **đúng hãng của bộ não chính** được dùng trước:
  bộ não là ChatGPT thì **gói ChatGPT** nghe (chỉ cần đã nối ChatGPT ở trang **Models**, không cần key);
  là Groq thì **Groq Whisper**; là OpenAI API thì **gpt-transcribe**.
- Đã cài **Bộ nghe tiếng Việt (offline)** ở trang **Công cụ** thì bộ này nghe trước, ngay trên máy bạn. Nó
  chỉ nghe tiếng Việt, chép số bằng chữ và không có dấu câu. Nghe không ra thì tai kế tiếp nghe thay.
- Claude, Antigravity và Grok không mở cổng nghe giọng cho gói của họ. Vì vậy khi bộ não thuộc một trong
  ba hãng này, Naota dùng tai tốt nhất đang có, theo thứ tự: Groq, gói ChatGPT, rồi key OpenAI. Không có
  tai nào thì dùng chữ của trình duyệt như trước.
- **Agent nghe bằng tai của chính nó.** Agent chọn model của hãng nào thì lời nói trong khung chat của
  agent đó, và tin thoại gửi tới bot chuyên trách của nó, được hãng ấy nghe. Agent để Mặc định thì theo
  bộ não chính. Trang Nhóm (nhiều agent cùng lúc) và trang Hội thoại dùng tai của bộ não chính.
- Một tai hỏng (mạng, hết hạn mức, gói từ chối) thì tai kế tiếp nghe thay câu đó. Tin thoại Telegram,
  Zalo cũng đi theo đúng thứ tự này.
- **Model của mỗi tai tự lên đời.** Mỗi ngày Naota hỏi Groq, OpenAI và Google danh sách model, rồi dùng
  bản nghe giọng mới nhất (bản đầy đủ, ổn định, nghe được tiếng Việt; không dùng bản thử nghiệm, bản rút
  gọn hay bản chỉ nghe tiếng Anh). Gói ChatGPT thì tự chọn model ở phía ChatGPT. Bản mới bị hãng từ chối
  thì câu đó được bản cũ nghe lại, và Naota gác bản mới sang một bên trong một ngày. Muốn giữ cố định một
  model Groq thì ghi tên vào `voice.stt_model`.
- **Chấm điểm trước khi đổi model.** Gặp bản mới, Naota cho bản mới và bản đang dùng cùng nghe 13 câu mẫu
  (tiếng Việt, tiếng Anh, và câu Việt xen thuật ngữ Anh như "Mở dashboard Facebook ads") đọc bằng giọng
  Edge, rồi đếm tỉ lệ sai từ và số thuật ngữ nghe đúng. Bản mới phải **không tệ hơn** mới được dùng. Tệ
  hơn thì giữ bản cũ, một tháng sau mới chấm lại bản đó. Mỗi lần chấm tốn chừng một phút âm thanh cho mỗi
  model, và chỉ chạy khi hãng ra model mới. Kết quả ghi ở `stt_models.json` trong thư mục dữ liệu của
  Naota; log máy chủ có dòng `[stt gate]`.
- Muốn chấm bằng giọng thật của bạn: thu vài câu, bỏ vào thư mục `stt_bench/real/` trong thư mục dữ
  liệu, và ghi vào `stt_bench/real/refs.tsv` mỗi dòng theo dạng
  `tên file<TAB>câu đúng<TAB>thuật ngữ|thuật ngữ`. Lần chấm sau sẽ dùng cả các câu này.
- Đo trên 20 câu lệnh Việt xen Anh: trình duyệt sai 41% số từ, qua tai Groq chỉ còn 14%. Mỗi câu mất thêm
  chừng 1 giây.
- Tai lỗi, chậm quá 8 giây, hoặc ra câu khác hẳn bản nháp (Whisper đôi khi bịa câu khi gặp tiếng ồn) thì
  Naota giữ chữ của trình duyệt, không mất lượt nói.
- Câu gửi đi là chữ của tai nếu có tai, không thì là chữ của trình duyệt lúc bạn nói xong câu. Đã gửi rồi
  thì AI không sửa lại tin trong lịch sử.

### Máy tự lo

- **Im lâu thì tạm ngắt, nói là nối lại.** Trong cuộc gọi ChatGPT Live, im 30 giây thì Naota tạm ngắt cho
  đỡ tốn hạn mức, thanh gọi ghi "Đang chờ, cứ nói là Naota nghe". Bạn cứ nói tiếp, không cần gọi tên:
  Naota bắt đầu nối lại ngay khi nghe được mấy chữ đầu, nên thường chỉ chừng 2 giây sau khi bạn ngừng nói
  là đã nghe Naota trả lời câu đó. Tiếng TV hay người bên cạnh nói đủ rõ cũng làm nó nối lại. Không còn
  công tắc "Tập trung khi đàm thoại".
- **Giữ màn hình sáng khi đang gọi.** Điện thoại khoá màn hình là trình duyệt cắt mic, nên trong lúc gọi
  Naota giữ cho màn hình không tự tắt; cúp máy thì màn hình tắt như thường. Bấm nút nguồn tắt hẳn màn
  hình thì cuộc gọi vẫn ngừng.

Các ô dưới đây đã bỏ khỏi trang, vì máy tự quyết được:

- **Đọc trả lời bằng giọng:** bỏ vì trùng với nút mic. Trong cuộc gọi Naota nói mọi câu trả lời; cúp máy
  (nút **Cúp máy**, nút mic hoặc **Esc**) là im. Gõ chữ ngoài cuộc gọi thì chỉ trả lời bằng chữ.
- **Ngôn ngữ nghe:** theo ngôn ngữ giao diện (giao diện tiếng Anh thì nghe `en-US`, còn lại `vi-VN`).
  Câu Việt xen tiếng Anh đã có tai nghe lại lo.
- **Im lặng rồi gửi:** cố định 1,2 giây. Mức bạn đã chọn ở bản cũ trên máy đó vẫn được dùng. Naota vẫn
  chờ lâu hơn sau "và", "nhưng", "thì" hay dấu phẩy, và nói "khoan", "đợi chút" vẫn làm Naota chờ.
- **Ngắt lời Naota bằng giọng:** luôn bật.
- **Nhịp hội thoại (thử nghiệm):** bỏ hẳn.
- **Tai nghe lại:** máy luôn tự chọn, xem mục ở trên.
- **Chế độ nói chuyện** (Chuẩn, Làn nhanh, Live): thay bằng đường gọi. Bộ não giọng nói nay là ô **Model
  trả lời nhanh** ở **Cài sâu hơn**.
- **Từ hay nghe nhầm:** Naota tự lập danh sách từ tên trợ lý và tên các MCP đã nối. Các từ bạn đã lưu
  trước đó vẫn được dùng.

## Phóng to khung chat

Làm việc lâu trong chat ở màn **Naota** thì bấm nút **⛶** ở góc mục TRÒ CHUYỆN để sang thẳng trang **Nói
chuyện**. Đó là khung chat cả màn hình: cột trái là **lịch sử hội thoại** (mở lại, tìm, đổi tên, xoá
phiên cũ, xem [Phiên hội thoại](04-phien-hoi-thoai.md)), cột phải là nội dung chat căn giữa cho dễ đọc,
ô nhập cao hơn để gõ dài.

Muốn về lại màn Naota thì bấm **‹ Thu nhỏ** trên thanh tiêu đề của trang Trò chuyện.

Vẫn chỉ có **một cuộc trò chuyện**: chat ở màn Naota hay ở trang Trò chuyện đều là cùng một mạch, cùng
một thanh model, cùng chỗ đính file. Nút phóng to không còn mở một lớp nổi riêng như trước. Ngày trước có
hai khung chat trông gần giống nhau mà chạy khác nhau, rất dễ nhầm.

## Hỏi về số liệu kinh doanh

Bảng thẻ số liệu cố định ở cột trái đã được gỡ. Trước kia, cứ mở dashboard là Naota lại tự quét một lượt
các nguồn đã kết nối để điền bảng đó. Việc này tốn hạn mức, trong khi phần lớn thời gian chẳng ai nhìn
tới.

Giờ muốn xem số thì cứ hỏi thẳng trong chat ("doanh thu hôm nay thế nào", "so với tuần trước"). Naota gọi
đúng nguồn đang nối (POS, kênh, quảng cáo...) và trả lời bằng lời, nên chỉ chạy khi bạn thật sự cần. Chi
tiết về nguồn số liệu xem [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md).

## Biểu đồ, ô số liệu và nút bấm trong câu trả lời

Khi trả lời bằng số thật (doanh thu, đơn hàng, chi phí quảng cáo), Naota có thể vẽ ngay trong khung chat:

- **Biểu đồ** cột hoặc đường cho xu hướng theo ngày, theo tuần (tối đa 24 mốc, 3 chuỗi số).
- **Ô số liệu:** vài con số chính kèm mức tăng giảm; giảm thì hiện màu đỏ.
- **Nút bấm** (tối đa 4) khi cần bạn chọn nhanh, ví dụ "Duyệt bản A" hay "Sửa lại". Bấm là gửi câu đó như
  bạn tự gõ; nút không cho thêm quyền gì.

Thẻ được vẽ từ dữ liệu nằm trong câu trả lời, nên mở lại hội thoại vẫn thấy. Telegram, Zalo và terminal
nhận bản chữ: biểu đồ thành từng dòng số, nút thành danh sách đánh số để trả lời bằng số. Chữ trông giống
khoá API trong thẻ được che đi trước khi vẽ.

## Naota nhớ lại các cuộc trò chuyện trước

Mở chat mới mà nhắc chuyện cũ ("làm tiếp landing page nước mắm hôm trước"), Naota tự tìm trong các chat
khác của chính bạn ở brain này, rồi đưa tối đa 3 đoạn trích ngắn đi kèm câu hỏi để hiểu ngữ cảnh. Chỉ chat
của chủ (khung chính, chat với trợ lý, Naota Core) mới được tìm. Chat Team, chatbot và hội thoại với
khách không bao giờ được đưa vào. Đoạn trích không lưu vào lịch sử chat. Muốn tắt thì đặt
`recall.enabled` thành `false` trong cài đặt.

## Tin thoại

Bảo Naota "đọc cho tôi nghe", "gửi tin thoại", hoặc muốn nghe báo cáo thay vì đọc, thì Naota gọi công cụ
`naota_voice_note`. Một đoạn nói ngắn (tối đa 1000 ký tự) được ghi thành file mp3 trong
`attachments/voice/` của brain, và khung chat hiện trình phát ngay cạnh link. Telegram nhận đúng dạng
**tin nhắn thoại** như người gửi tự ghi âm: có sóng âm, có nút tua nhanh 1,5x hay 2x, thông báo ghi "Tin
nhắn thoại". Máy chủ thiếu ffmpeg thì Telegram nhận file mp3 như trước. Naota vẫn viết nội dung đó thành
chữ ở bên dưới. Giọng đọc là Edge miễn phí, tự chọn theo ngôn ngữ của câu.

Nhắc hẹn còn có ô **Đọc thành tiếng (gửi kèm tin thoại)**: tới giờ, câu nhắc hay kết quả báo cáo được gửi kèm một tin thoại.
Nếu Naota đang mở trên máy tính hay điện thoại thì tin thoại tự phát ngay như một cuộc gọi (trình duyệt
chặn tự phát thì bấm nút phát).

Muốn Naota **gọi điện đúng giờ** thì tick ô **Gọi điện cho tôi khi tới giờ** (hoặc nói trong chat "7h sáng gọi đọc báo
cáo doanh thu cho anh"). Tới giờ, trang Naota đang mở sẽ đổ chuông và hiện thẻ cuộc gọi đến với hai nút
**Nghe** và **Từ chối**. Bấm Bắt máy là vào cuộc gọi giọng nói như khi bấm mic (ChatGPT Live nếu đã bật,
giọng cơ bản nếu chưa). Naota đọc ngắn gọn nội dung nhắc hay báo cáo, rồi hỏi bạn cần gì thêm, và bạn nói
tiếp như một cuộc gọi thường. Không nghe máy trong 45 giây thì coi là cuộc gọi nhỡ, nội dung vẫn nằm trong
khung chat. Không mở Naota thì không có chuông, nhưng Telegram vẫn nhận tin như mọi nhắc hẹn khác. Đây là
cuộc gọi trong app Naota, không phải cuộc gọi tới số điện thoại.

## Giữ ấm bộ nhớ đệm (dành cho Claude Code, gói Pro/Max)

Gói Pro/Max giữ bộ nhớ đệm của Claude Code trong 1 giờ. Nghỉ quá 1 giờ thì tin tiếp theo phải nạp lại cả
cuộc trò chuyện, tốn nhiều hạn mức nếu chat dài. Ở **Cài đặt → Mức dùng**, mục ngân sách có ô **Giữ ấm
bộ nhớ đệm**. Bật lên thì khoảng 50 phút sau tin cuối, Naota gửi một yêu cầu rất nhỏ (không dùng công cụ,
không ghi vào cuộc trò chuyện) để bộ nhớ đệm được giữ thêm 1 giờ. Việc này chỉ chạy trong 2 giờ sau tin
cuối, không bao giờ chạy khi chat đang trả lời, và dừng ngay khi gói báo hết lượt hoặc bộ nhớ đệm đã
nguội. Đây vẫn là việc chạy nền trên gói, nên mặc định tắt.

## Dùng trên điện thoại

Khi màn hình hẹp dưới 860px, giao diện đổi hẳn cho vừa:

- Thanh điều hướng thu vào ngăn kéo. Bấm nút **☰** để mở; bấm vào nền mờ, chọn một mục hoặc nhấn Esc để
  đóng.
- Nút **+** (hội thoại mới) chuyển lên thanh trên. Chip model vẫn ở trong khung nhập, cạnh chip Mức nghĩ,
  như trên máy tính.
- Nhóm **Hệ thống** (chọn brain, nút đổi tông sáng tối, dải HỆ THỐNG và MCP) chuyển xuống đáy ngăn kéo
  điều hướng.
- Lời nhắc trong ô nhập rút gọn thành "Nói hoặc gõ cho Naota…".
- Nút **🕘 Lịch sử** ở thanh trên bị ẩn (trang **Hội thoại** đã có lịch sử).
- Không có nút loa ở đâu cả: gọi bằng nút mic hay không quyết định Naota có nói thành tiếng hay không.
- Không có chuột để rê, nên **chạm vào một tin nhắn** để hiện hàng nút của đúng tin đó; chạm ra chỗ khác
  thì hàng nút ẩn đi.
- Trong trang **Hội thoại**, nút **🕘** trên thanh tiêu đề mở và đóng ngăn lịch sử trượt ra từ bên trái.

## Dòng chữ trạng thái giữa màn hình nghĩa là gì

Dòng chữ ngay dưới quả cầu cho biết Naota đang làm gì:

| Chữ hiện ra | Nghĩa |
|---|---|
| ĐANG CHỜ BẠN | Đang rảnh, đợi bạn |
| ĐANG LẮNG NGHE | Đang lắng nghe bạn nói |
| LUÔN ĐANG NGHE | Cuộc gọi đang diễn ra, mic luôn mở |
| ĐANG NGHĨ | Bộ não đang xử lý câu bạn hỏi |
| ĐANG DÙNG <tên tool> | Bộ não đang dùng một công cụ (POS, lịch, mở trang...) |
| ĐANG ĐỌC TRẢ LỜI | Naota đang đọc câu trả lời |
| CHỜ BẠN NÓI | Bạn vừa nói "khoan" hay "đợi chút", Naota im lặng chờ bạn nói tiếp |
| DỪNG TẠM, VẪN NGHE BẠN | Nghi bạn chen ngang, Naota ngừng đọc 2 giây xem bạn có nói thật không |
| ĐANG NỐI LẠI | Máy chủ bị mất kết nối, đang nối lại |
| · MẠNG ĐANG CHẬM | Đuôi thêm vào: một đoạn giọng đọc mất hơn 2,5 giây mới phát được |
| · N VIỆC CHẠY NGẦM | Đuôi thêm vào: đang có N việc chạy nền ở trang Việc cần làm |

## Tra nhanh các nút và phím tắt

Các nút quanh khung chat:

| Nút | Nằm ở | Tác dụng |
|---|---|---|
| ＋ | Đầu hàng nút | Mở menu: đính kèm file hay ảnh, **Ghim thư mục làm việc**, chọn file trong brain, lệnh và skill "/", **Kết nối dữ liệu** (kèm tình trạng), **Gọi trợ lý hoặc quy trình** |
| Mic | Cạnh nút gửi | Gọi Naota; khi đang gọi thì nút thành **Cúp máy** |
| Mũi tên | Ở cuối hàng nút | Gửi đi tin nhắn |
| Ô vuông | Thế chỗ nút gửi khi đang chạy | Dừng lượt đang trả lời và ngừng đọc |
| ⛶ | Ở góc mục TRÒ CHUYỆN | Mở rộng khung chat |
| 🕘 Lịch sử | Góc trên bên phải | Mở khung chat rộng kèm lịch sử hội thoại |
| Badge engine | Cạnh chữ TRÒ CHUYỆN | Engine và model thật của lượt vừa chạy |
| Chip model | Ở hàng nút dưới ô gõ | Đổi model và nhà cung cấp |
| Chip Mức nghĩ | Nằm cạnh chip model | Thanh trượt chỉnh độ sâu suy nghĩ |
| Tia sét | Cạnh chip Mức nghĩ | Bật hay tắt Fast mode |
| 📁 Chip thư mục | Cạnh tia sét, chỉ hiện khi đã ghim | Thư mục mà hội thoại này đang làm việc bên trong. Bấm để đổi thư mục hoặc bỏ ghim |

Phím tắt:

| Phím | Kết quả |
|---|---|
| **Enter** | Gửi đi tin nhắn đang soạn |
| **Shift + Enter** | Xuống một dòng mới trong tin nhắn |
| **Ctrl + V** | Dán ảnh, hoặc dán đoạn văn bản dài để thành file .txt đính kèm |
| **Ctrl + U** | Mở chọn file để đính kèm |
| **/** (đầu ô nhập) | Mở menu lệnh; ↑ ↓ để chọn, Enter hoặc Tab để chốt |
| **Esc** | Gác máy (kết thúc cuộc gọi giọng nói); đóng menu lệnh; đóng panel artifact. **Tắt** dừng câu trả lời |

## Mẹo

- Muốn nói dài nhiều câu mà không sợ Naota gửi sớm thì gọi Naota (nút mic) và nói liền mạch; chỉ ngừng
  hẳn khi đã nói xong.
- Muốn lặng lẽ đọc chữ: cúp máy rồi gõ, Naota chỉ trả lời bằng chữ.
- Gửi nhiều ảnh chụp màn hình một lúc bằng cách kéo thả tất cả vào cửa sổ; Naota xử lý từng cái.
- Quen nói tiếng Anh thì đổi ngôn ngữ giao diện sang tiếng Anh (**Cài đặt → Chung**), vì Naota nghe theo
  ngôn ngữ giao diện.
- Muốn dán nguyên một bài dài vào ô chat thì cứ dán: quá ngưỡng thì Naota mời bạn đính kèm thành file
  `.txt`, khung chat vẫn gọn.
- Muốn hỏi lại một câu cũ nhưng đổi vài chữ: bấm **↺** trên tin cũ, sửa trong ô nhập rồi gửi, khỏi gõ lại
  từ đầu. Nhớ rằng ↺ xoá mọi thứ bên dưới câu đó.
- Nút **⛶** trên mục TRÒ CHUYỆN và mục **Trò chuyện** trên thanh bên dẫn tới cùng một chỗ, đường nào
  tiện thì dùng.

## Sự cố hay gặp

- **Trong chat có một câu bạn không hề gõ.** Gần như chắc chắn là mic đã nghe tiếng trong phòng (nhạc,
  TV, người khác nói), chép thành chữ và gửi luôn, vì nói xong một câu là Naota gửi ngay chứ không hỏi
  lại. Nhìn dòng chữ giữa màn hình: còn **ĐANG NGHE** hay **ĐANG NGHE • LUÔN** nghĩa là mic vẫn mở; bấm
  nút mic hoặc **Esc** để tắt. Naota đang đọc thành tiếng cũng không tự mở lại mic khi bạn đã cúp máy.
  Muốn bỏ câu lạ đó thì mở một hội thoại mới. Naota không có cách nào tự gõ vào ô chat của bạn; mọi kết
  quả chạy nền đều hiện ở bong bóng bên trái.
- **Trình duyệt không nghe được.** Naota báo "Trình duyệt này không dùng được giọng nói. Hãy mở bằng Chrome/Edge." Hãy
  mở dashboard bằng Chrome hoặc Edge.
- **Micro không chạy.** Trình duyệt đang chặn quyền dùng micro. Vào phần quyền của trang trong trình duyệt,
  cho phép micro, rồi tải lại trang.
- **Nhấn Esc rồi mà câu trả lời vẫn chạy tiếp.** Đúng như thiết kế: Esc là cúp máy, tắt mic và tắt giọng,
  còn câu trả lời vẫn được viết tiếp thành chữ. Muốn dừng hẳn lượt thì bấm nút dừng (ô vuông) trên thanh
  nhập, hoặc gõ `/stop`.
- **Không nghe thấy Naota nói.** Naota chỉ nói thành tiếng trong cuộc gọi, nên hãy bấm mic để gọi. Đang
  gọi mà vẫn im: kiểm âm lượng máy, rồi bấm "▶ Nghe thử giọng" trong **Cài đặt → Giọng nói** để thử riêng phần
  đọc. Nếu dùng giọng OpenAI hay ElevenLabs, xem Naota có báo lỗi giọng không (hết hạn mức, sai key, mất
  mạng); Naota không tự đổi sang giọng khác.
- **Gõ "/" mà không thấy menu.** Dấu "/" phải đứng đầu ô nhập hoặc ngay sau một khoảng trắng, và chưa có
  dấu cách theo sau. Vẫn không có dòng skill nào thì brain đang chọn chưa có skill nào được bật.
- **Bấm nút lựa chọn của Naota mà không có tác dụng.** Đó là hàng nút của lượt cũ, đã bị khoá khi bạn gửi
  tin mới. Cứ gõ câu trả lời bằng tay.
- **Ảnh trong hội thoại thành ô xám "Ảnh đã hết hạn".** File nằm trong vùng cache `attachments/` đã quá
  30 ngày, hoặc bị dọn vì chạm trần 300MB. Nhờ Naota tạo lại, và lần sau hãy chép ảnh quan trọng sang
  thư mục khác trong brain.
- **Sơ đồ không vẽ ra, chỉ thấy mã.** Thư viện vẽ sơ đồ được tải từ mạng, mà máy đang offline hoặc bị
  chặn. Nội dung vẫn còn nguyên ở tab Mã gốc.
- **Nhờ tạo ảnh mà báo chưa kết nối ChatGPT.** Vào trang **Models** đăng nhập ChatGPT (OAuth, không cần
  API key) rồi thử lại.
- **Câu trả lời trống.** Nếu ô trả lời hiện dòng gợi ý thử lại hoặc đổi model, có thể model đang chọn
  đang trục trặc. Xem [Models & engine](10-models-va-engine.md) để đổi model hay engine.
- **File tải mãi không xong.** File lớn hoặc mạng chậm; thẻ file sẽ báo lỗi cụ thể (quá thời gian tải,
  lỗi máy chủ). Thử lại với file nhỏ hơn, hoặc kiểm tra kết nối mạng.

## Đọc thêm

- [Phiên hội thoại](04-phien-hoi-thoai.md): lưu, mở lại, đổi tên, xoá hội thoại cũ.
- [Skills](06-skills.md): viết và gọi skill bằng lệnh `/slug`.
- [Models & engine](10-models-va-engine.md): các nhà cung cấp model và cách đổi engine.
- [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md): nối nguồn dữ liệu để hỏi số thật.
- [Quản lý tệp tin](05-quan-ly-tep-tin.md): cột BỘ NÃO bên trái và trang Tài liệu.
- [Task & Dataview trong note](19-task-va-dataview.md): khối `dataview` và `tasks` trong câu trả lời.
- [Kênh Telegram](11-telegram.md) và [Kênh Zalo](12-zalo.md): chat với Naota ngoài dashboard.

Vẫn chưa xong? Đọc [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).
