# Kênh Telegram

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/11-telegram.md)*

Bật bot Telegram là hỏi được Naota ngay trên điện thoại, không cần mở dashboard. Bạn nhắn cho bot như nhắn cho một người. Naota trả lời bằng đúng bộ não và bộ nhớ đang chạy trên máy hay VPS của bạn.

## Kênh này làm được gì

- Bạn tạo một bot Telegram riêng (miễn phí), dán token vào Naota, và chỉ cho tài khoản của bạn dùng.
- Bật xong, tin thường nào bạn gửi bot cũng được Naota trả lời. Trong lúc làm, bot vừa hiện "đang gõ" của Telegram, vừa gửi một tin trạng thái tự đổi chữ theo tiến độ, rồi tự xoá khi câu trả lời tới.
- Có sẵn các lệnh gõ nhanh (bắt đầu bằng `/`) để xem trạng thái, đổi model, dừng câu đang chạy, mở hội thoại mới, lưu note vào brain.
- Qua Telegram, Naota vẫn có đủ MCP và skill: hỏi số liệu bán hàng, quảng cáo, đọc và ghi file trong vault đều được. Engine nào cũng vậy (Claude Code, ChatGPT/Codex, OpenRouter, Claude API, OpenAI API), vì công cụ của Naota đi qua MCP Hub chứ không gắn riêng vào engine nào.
- File đi được hai chiều. Bạn gửi ảnh hay tài liệu để Naota đọc, và file Naota tạo ra trong lượt sẽ tự gửi về cho bạn.
- **Ra lệnh bằng giọng nói**: giữ nút micro, nói một câu, Naota chép thành chữ rồi làm như bạn gõ tay. Cần một bộ nghe: gói ChatGPT đã nối, một API key (Groq, OpenAI, Gemini), hoặc bộ nghe offline.
- **Nhận tin thoại từ Naota**: bảo Naota "đọc cho tôi nghe", hoặc bật **Đọc thành tiếng** cho nhắc hẹn, bot sẽ gửi về một tin nhắn thoại như người thật ghi âm.
- Câu trả lời chạy nền: đang trả lời dở bạn vẫn gửi được `/stop` để dừng.

Engine và model xem ở [Models & engine](10-models-va-engine.md). Công cụ MCP xem ở [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md).

## Tìm trong Naota ở đâu

1. Mở dashboard Naota (mặc định `http://localhost:7777`).
2. Ở thanh điều hướng bên trái, xem nhóm **Kết nối**, bấm **Kênh của tôi**.
3. Thẻ **Telegram** có các ô: bật tắt bot, Bot token, Chat ID được phép dùng, cùng hai nút **Lưu và bật kênh** (kênh đã bật thì nút ghi **Lưu lại**) và **Gửi thử**.

## Chuẩn bị Bot token và Chat ID

Hai thông tin này bắt buộc phải có. Làm trên app Telegram, điện thoại hay máy tính đều được.

### Lấy Bot token từ BotFather

1. Trong Telegram, tìm **@BotFather** (có tick xanh) và mở chat.
2. Gõ `/newbot` rồi làm theo: đặt tên hiển thị, sau đó đặt username có đuôi `bot` (ví dụ `naota_cua_toi_bot`).
3. BotFather gửi lại một chuỗi dạng `123456789:ABCdef...`. Đó là **Bot token**. Giữ kín, vì ai có token là điều khiển được bot.

### Lấy Chat ID của bạn và của người dùng chung

Chat ID là số định danh của một tài khoản Telegram. Naota dùng nó làm danh sách cho phép: chỉ ID có trong danh sách mới nhắn được với bot.

1. Trong Telegram, tìm **@userinfobot**, mở chat và bấm Start.
2. Nó trả về dòng `Id: 123456789`. Số đó là **Chat ID** của bạn.
3. Ghi lại để dán vào Naota ở bước sau.

Muốn cho người khác dùng chung bot (vợ hay chồng, nhân viên...), nhờ từng người làm đúng hai bước trên để lấy Chat ID. Mỗi người cũng phải mở bot của bạn và bấm **Start** một lần, vì Telegram chỉ cho bot nhắn với người đã Start.

## Làm từng bước

### Bước 1: Cài và bật bot

1. Trên dashboard, vào **Kênh của tôi** (nhóm **Kết nối**), chọn tab **Telegram**.
2. Ở phần **1. Nối bot vào**, dán token vào ô **Bot token**. Token đã lưu thì cạnh nhãn hiện "✓ lưu xong"; không muốn đổi thì để trống ô này.
3. Ở phần **2. Những ai được dùng**, dán Chat ID vào ô **Chat ID được phép**. Nhiều người dùng chung thì dán nhiều ID, ngăn bằng dấu phẩy, ví dụ `123456789, 987654321`.
4. Bấm **Lưu và bật kênh** ở cuối tab.

Naota lưu cấu hình và khởi động bot luôn, không cần nút restart riêng. Sau vài giây, nhãn cạnh tên kênh đổi từ "Đang mở lên" sang "Đang làm việc". Về sau muốn tạm tắt bot thì gạt **công tắc** **Bật kênh** ở đầu tab. Công tắc có tác dụng ngay, không cần bấm Lưu, và token vẫn được giữ.

### Bước 2: Xem bot đã nhận tin chưa

Nhãn màu cạnh tên kênh và khung ngay bên dưới cho biết trạng thái thật của bot. Chấm màu trên tab cũng vậy, để liếc một lượt cả sáu kênh. Các trạng thái:

- **🟢 Đang đón tin**: bot chạy tốt, nhắn là Naota trả lời. Dòng này kèm dòng "Cho phép N chat ID", hoặc cảnh báo "MỌI NGƯỜI nhắn được (chưa giới hạn ID)".
- **⚪ Chưa cài**: chưa có token. Làm Bước 1 rồi bấm Lưu rồi bật kênh.
- **⚪ Tắt rồi**: có token rồi nhưng công tắc đang tắt. Gạt công tắc để bật.
- **⏳ Bot đang bật lên**: vừa bật, đợi vài giây.
- **🔴 409**: token này đang chạy (poll) ở chỗ khác, hoặc còn webhook. Xem phần trục trặc bên dưới.
- **⚠ Bot bị lỗi**: lỗi khác, dòng này có kèm mô tả.
- **⚪ Bot đang ở trạng thái tắt**: bot đã dừng và chưa bật lại.

Cần nhớ: gửi test thành công KHÔNG có nghĩa là bot đang nhận tin. Test chỉ cho thấy token và Chat ID đúng. Muốn chắc bot nhận tin thì dòng trạng thái phải là 🟢 **Đang nhận tin**.

### Bước 3: Gửi tin test (không bắt buộc)

1. Bấm **Gửi thử**.
2. Token và Chat ID đúng thì Naota gửi vào chat Telegram của bạn tin "✅ Naota Telegram đã kết nối. Nhắn câu hỏi bất kỳ nhé." Dòng trạng thái báo "✅ Tin thử đã được gửi." Có nhiều ID thì báo kiểu "✅ Tin thử đã được gửi tới 2/3 ID." kèm lỗi của ID hỏng.
3. Chưa lưu đủ token và Chat ID thì nút test báo thiếu cấu hình. Bấm Lưu rồi bật kênh trước rồi thử lại.

### Bước 4: Hỏi Naota qua Telegram

1. Mở chat với bot của bạn.
2. Gõ câu hỏi như chat bình thường, ví dụ "Hôm nay có task gì cần làm?" hay "Tóm tắt vault giúp tôi".
3. Bot hiện "đang gõ" kèm một tin trạng thái tạm, rồi gửi câu trả lời. Câu dài được tự chia thành nhiều tin.
4. Đang trả lời mà bạn gửi câu mới thì bot báo "⏳ Đang xử lý câu trước. Gửi /stop để dừng rồi hỏi lại." Mỗi người chỉ chạy một lượt một lúc.

## Tin trạng thái tự đổi chữ, xong thì thành dòng vết

Vừa nhận câu hỏi, bot gửi bạn một tin thật: **🤔 Naota đang xử lý…**. Tin này KHÔNG được gửi lại lần nữa mà được **sửa ngay tại chỗ** theo tiến độ, luôn mở đầu bằng ⏳:

- **🤔 Naota đang xử lý…**: vừa nhận câu hỏi, đang bắt đầu lượt.
- **⏳ ⚙ Đang gọi: `<tên tool>`**: engine Claude đang gọi một công cụ (Read, Write, tool MCP...).
- **⏳ ⚙ Đang gọi công cụ: `<tên tool>`**: engine API (OpenRouter, OpenAI API, Claude API) đang gọi công cụ qua MCP Hub.
- **⏳ ✓ Nhận kết quả - đang phân tích…**: công cụ đã trả dữ liệu, engine đang đọc.
- **⏳ ✍ Đang soạn câu trả lời…**: đã bắt đầu viết.

Vài điều nên biết:

- Tin trạng thái chỉ đổi tối đa **2,5 giây một lần**, nên đừng đợi nó nhảy liên tục. Giới hạn này giúp Telegram không chặn bot vì gửi dày quá.
- Tin này **gửi im lặng, điện thoại không rung**. Nó chỉ để bạn nhìn khi đang mở chat chờ. Cả lượt chỉ có một tiếng chuông, lúc câu trả lời thật tới, và thông báo hiện đúng nội dung câu trả lời.
- Xong việc, bot **không xoá tin trạng thái nữa**. Lần sửa cuối biến nó thành một dòng vết gọn, còn câu trả lời là một tin mới ngay bên dưới. Trước đây tin này bị xoá hẳn nên nhiều người tưởng bot lỗi.
- Dòng vết ghi lượt đó gọi công cụ nào và mất bao lâu, ví dụ `⚙ pos_statistics · Read · 8s`. Lượt không dùng công cụ thì ghi `✓ Trả lời trực tiếp · 3s`. Nhờ vậy bạn phân biệt được con số vừa lấy từ POS thật với câu trả lời không tra gì, và dòng này còn nằm lại trong lịch sử để xem sau.
- Gõ `/stop` giữa chừng thì tin trạng thái đổi thành **⏹ Đã dừng.** và lượt đó không có câu trả lời nào nữa.
- Dòng "⚙ Đang gọi..." là bằng chứng Naota đang dùng MCP thật (POS, quảng cáo, lịch, file...), không phải trả lời suông.
- Các tin trạng thái này chỉ có ở **bot Naota của bạn**. [Bot chuyên trách](25-chatbot.md) tiếp khách thì giấu hết, chỉ để chấm "đang nhập…" cho giống người thật.

## Gửi file cho bot và nhận file từ bot

File đi được cả hai chiều. Đây là cách nhanh nhất để đưa một tấm ảnh hay tài liệu vào brain khi đang ở ngoài.

### Bạn gửi ảnh hoặc file cho bot

1. Gửi thẳng ảnh hay file tài liệu vào chat với bot. Muốn nói rõ ý thì thêm caption.
2. Gateway tải file về `inbox/telegram/` **của brain đang chọn cho phiên Telegram của bạn** (đổi bằng `/brain`), rồi đưa đường dẫn đó vào tin cho engine đọc.
3. Naota đọc file ngay tại chỗ và trả lời như thường. File trùng tên không bị ghi đè: Naota thêm đuôi `_1`, `_2`.

Giới hạn cần nhớ:

- **Tải về tối đa 20MB.** Đây là giới hạn của Telegram bot API, không phải của Naota. File to hơn thì bot báo không tải được và gợi ý cách gửi khác.
- **Tin thoại (ghi âm) thì Naota nghe được**, xem mục ngay dưới.
- **Video và video note thì Naota chưa xem được.** Bot sẽ nhờ bạn gõ chữ, gửi tin thoại, hoặc gửi lại dưới dạng file tài liệu.
- Caption là một lệnh cũng được hiểu đúng. Ví dụ chụp hoá đơn rồi đặt caption `/notes hoá đơn thép hộp hôm nay` thì Naota chạy lệnh `/notes` với đúng tấm ảnh đó, không coi cả cụm là chữ thường.
- `inbox/` là **vùng cache**, không phải kho tri thức. File cũ quá **30 ngày**, hoặc khi cache vượt **300MB**, sẽ bị dọn tự động. Cần giữ lâu thì bảo Naota rút nội dung thành ghi chú `.md` hoặc chuyển sang thư mục khác trong brain. Xem [Quản lý tệp tin](05-quan-ly-tep-tin.md).

### Ra lệnh bằng ghi âm

Giữ nút micro trong Telegram, nói, rồi thả tay. Naota chép câu đó thành chữ và làm y như bạn gõ. Tiện nhất là khi đang lái xe hay tay đang bận.

**Phải có một bộ nghe**, tức thứ chuyển giọng nói thành chữ. Chỉ cần một trong các cách sau:

- **Gói ChatGPT** đã nối ở trang **Models**: đăng nhập là xong, không cần key.
- **API key** của Groq (lấy ở [console.groq.com](https://console.groq.com), có gói miễn phí), OpenAI hoặc Google Gemini, dán ở trang **Models**.
- **Bộ nghe offline**: vào trang **Công cụ** bấm cài, nghe ngay trên máy, không cần key. Bản tiếng Việt nhẹ (khoảng 150 MB), cài xong được dùng trước; bản Whisper nặng khoảng 1 GB, nghe nhiều thứ tiếng.

Chưa có bộ nào mà gửi tin thoại thì Naota trả lời là cần bộ nghe, kèm chỉ dẫn, chứ không im lặng. Có rồi thì tin thoại kế tiếp nghe được ngay, **không cần tắt bật lại bot**.

Thêm vài điều:

- **Có nhiều bộ nghe thì Naota thử lần lượt.** Bộ của nhà cung cấp đang làm bộ não chính được dùng trước. Bộ nào hết hạn mức hay lỗi thì bộ sau nghe thay. Key dùng chung với phần chat, không bắt buộc đổi model chính.
- **Naota nghe tiếng Việt.** Whisper được gợi ý trước ngôn ngữ, nên câu ngắn không bị đoán nhầm sang tiếng khác rồi dịch luôn.
- **Việc tác động ra ngoài thì Naota hỏi lại trước.** Gửi tin, đăng bài, đặt lịch, tiêu tiền, sửa file: Naota mở đầu bằng "Em nghe: ..." rồi đợi bạn xác nhận. Máy vẫn có thể nghe nhầm, mà các việc đó làm rồi thì không rút lại được. Hỏi số liệu, tra cứu, tóm tắt thì làm luôn, không hỏi lại.
- **File ghi âm không được lưu vào brain.** Naota nghe xong chỉ giữ chữ, không để lại file `.ogg` trong `inbox/`.
- Tin thoại kèm caption `/notes` vẫn chạy đúng lệnh, với nội dung là câu bạn vừa nói.
- Không nghe ra chữ (im lặng, ồn quá) hay mọi bộ nghe đều lỗi thì bot nói rõ lý do và nhờ bạn gõ. Không có trường hợp nào bot im.

Kênh Zalo cũng nghe được tin thoại, và dùng **chung các bộ nghe** này: cài một lần là cả hai kênh chạy. Xem [Kênh Zalo Bot](26-kenh-zalo-bot.md).

### Naota gửi tin thoại cho bạn

Bảo Naota "đọc cho tôi nghe", "gửi tin thoại", hoặc tick ô **Đọc thành tiếng** khi tạo nhắc hẹn (nói trong chat cũng được: "7h sáng nhắc tôi dậy, đọc thành tiếng"). Bot gửi câu trả lời bằng chữ, kèm một **tin nhắn thoại** y như người ghi âm: có sóng âm, có nút tua 1,5x hay 2x, và thông báo trên điện thoại ghi "Tin nhắn thoại".

- Tin thoại dài tối đa 1000 ký tự, đọc bằng giọng đã chọn ở **Cài đặt → Giọng nói**.
- Máy chủ Naota cần ffmpeg. Bản Docker và lệnh cài trên Linux, macOS đã có sẵn. Bản cài Windows thì chưa, cài thêm ffmpeg là được. Thiếu ffmpeg, hoặc bạn đã tắt nhận tin nhắn thoại trong cài đặt riêng tư của Telegram, thì bot gửi file mp3 thay vào.
- Telegram không tự phát tin thoại khi tới, và bot Telegram không gọi điện được (giới hạn của Telegram). Muốn được đánh thức thật thì dùng báo thức điện thoại, hoặc ô **Gọi điện cho tôi khi tới giờ** khi đang mở trang Naota.

### Bot gửi file về cho bạn

File Naota tạo trong lượt được **tự đính kèm ngay sau câu trả lời**, bạn không phải xin. Có ba nguồn:

- File Naota ghi bằng công cụ Write trong chính lượt đó.
- File có đường dẫn tuyệt đối được nhắc trong câu trả lời cuối.
- Ảnh hay tệp trong vault được nhúng kiểu markdown đường dẫn tương đối, ví dụ `![](attachments/anh.png)`, đúng cách Naota trả ảnh vừa tạo.

Giới hạn và cách chạy:

- Tối đa **10 file một lượt**, mỗi file dưới **50MB** (giới hạn gửi tài liệu của Telegram).
- Chỉ file **vừa tạo hoặc vừa sửa trong lượt đó** mới được gửi. Nhắc tên một file cũ không làm bot gửi lại, để tránh spam.
- Ảnh `.jpg .jpeg .png .webp .gif` dưới **10MB** được gửi dạng ảnh, xem trước ngay trong chat. Còn lại gửi dạng tài liệu. Ảnh bị Telegram từ chối thì tự chuyển sang gửi dạng tài liệu.
- Ảnh đã gửi riêng thì dòng markdown `![...](...)` tương ứng được gỡ khỏi câu trả lời, để bạn không thấy một cụm chữ trơ trọi cạnh tấm ảnh thật.
- Gửi hỏng thì bot nói thẳng: "⚠ Không gửi được file `<tên>`: `<lý do>`".
- Chữ đi trước, file đi sau, cho thứ tự đọc tự nhiên.

## Khi Naota hỏi lại bằng danh sách đánh số

Trên dashboard, khi phải hỏi lại một thông số quan trọng (kỳ thời gian, shop nào...), Naota vẽ mấy nút bấm. Telegram chỉ có chữ, không vẽ được nút như thế, nên Naota đổi khối lựa chọn thành **câu hỏi kèm danh sách đánh số**, tối đa 4 lựa chọn. Ví dụ câu "Anh muốn xem doanh thu kỳ nào?" đi kèm ba dòng "1. Tuần này", "2. Tháng này", "3. So tháng trước".

Bạn trả lời bằng đúng con số, ví dụ `2`, hoặc gõ thẳng điều mình muốn. Naota đọc con số theo ngữ cảnh câu vừa hỏi nên hiểu ngay, không cần cú pháp đặc biệt.

## Lệnh gõ nhanh trong Telegram

Gõ `/` trong chat (hoặc bấm nút Menu của bot) để hiện danh sách lệnh:

- `/help`: xem hướng dẫn và danh sách lệnh.
- `/status`: xem provider, model, brain đang dùng, và bot có đang bận trả lời không.
- `/skills`: liệt kê skill có trong vault (gõ `/tên-skill` để gọi).
- `/notes`: lưu tin nhắn (kèm ảnh) vào Sources của brain. Gõ `/notes <nội dung>`, hoặc gửi ảnh với caption `/notes ...`.
- `/agents`: liệt kê agent và cho biết có lượt nào đang chạy không.
- `/workflows`: liệt kê workflow.
- `/model`: xem hoặc đổi model. Gõ `/model` không kèm gì để mở bảng nút chọn, hoặc gõ thẳng tên (ví dụ `/model sonnet`).
- `/brain`: xem hoặc đổi brain (vault) cho RIÊNG phiên của bạn. Gõ `/brain` để mở bảng nút chọn, hoặc gõ thẳng tên (ví dụ `/brain Cửa hàng`). Đổi xong thì hội thoại reset để nạp đúng bộ nhớ của brain mới. Người khác và dashboard không bị ảnh hưởng. File bạn gửi lên cũng vào inbox của brain đã chọn.
- `/retry`: gửi lại câu hỏi gần nhất.
- `/usage`: token và chi phí Naota đo được hôm nay và từ trước tới nay, kèm số dư OpenRouter nếu có key.
- `/tasks`: việc nền đang chạy, chờ duyệt, bị kẹt hay đang xếp hàng của brain đang chọn cho phiên này. Có cảnh báo nếu "Tự vận hành" đang tắt.
- `/memory`: mục lục bộ nhớ dài hạn của brain đang chọn cho phiên này.
- `/plan <việc>`: một lượt chỉ đọc và đề xuất kế hoạch, chưa làm gì ra ngoài. Trên Telegram đây là lời dặn cho model, chưa có cổng chặn ở hub như trên web.
- `/stop`: dừng ngay câu đang trả lời.
- `/reset`: mở hội thoại mới, quên ngữ cảnh cũ.
- `/cli`: chuyển sang engine Claude (Claude Code).
- `/or`: chuyển sang engine OpenRouter (chat + MCP nhiều model).

`/notes` không có xử lý riêng trong bot. Nó chạy đúng đường của một skill, nên cũng cần engine khác OpenRouter (xem mục dưới). Chi tiết skill này ở [Skills](06-skills.md).

Cách dùng `/model` cho đúng:

- Gõ `/model` thì hiện bảng nút. Đầu tiên chọn nhà cung cấp ĐÃ KẾT NỐI (nhà đang dùng có dấu ✓ kèm số model), sau đó là lưới model 2 cột, 8 model mỗi trang, lật trang bằng nút ◀ ▶. Danh sách model lấy THẲNG từ nhà cung cấp, không phải danh sách viết cứng: OpenRouter hiện đủ vài trăm model, Antigravity hiện đúng dàn model của Antigravity IDE.
- Gõ thẳng tên cũng được. Tên có dấu `/` (ví dụ `openai/gpt-4o`) là model OpenRouter. Tên `gpt-...` hoặc `...-codex` là model ChatGPT (cần đã nối OAuth). Còn lại (ví dụ `opus`, `sonnet`, `fable`) là model Claude.
- Bảng nút hiện **đủ 10 nhà cung cấp** như trang Models trên dashboard, có cả **Antigravity CLI**. Trước đây bảng này là một danh sách chép tay 5 dòng, nên những nhà thêm sau không đổi được từ điện thoại. Nhà nào chưa liệt kê được model (hay gặp khi CLI đã cài mà chưa đăng nhập) thì được ẩn cho gọn, trừ nhà đang dùng.
- Gõ `/model <tên model>` thì Naota tìm tên đó trong danh sách thật của các nhà đã nối rồi chuyển sang đúng nhà. Tên có ở nhiều nhà mà không nhà nào đang dùng thì Naota hỏi lại chứ không đoán, vì đoán sai là lặng lẽ đổi cả đường tính tiền (gói thuê bao khác với API tính theo lượt gọi).
- **Đổi model trên Telegram chỉ ghim cho ĐÚNG cuộc trò chuyện đó.** Nó không đổi model chính trên web, và các cuộc Telegram khác vẫn theo model chính. Cuộc nào chưa ghim thì đổi theo mỗi khi bạn đổi model trên web. `/model theo` để gỡ ghim, `/model ghim` để ghim vào model đang chạy. `/status` cho biết cuộc trò chuyện đang ghim hay đang theo model chính.

## MCP và skill qua Telegram

- **Engine nào cũng dùng được MCP của Naota qua Telegram**, vì công cụ đi qua MCP Hub, không gắn cứng vào một engine. Chính chữ `/help` của bot cũng ghi: "ChatGPT/Codex và OpenRouter đều dùng được MCP của Naota." Bạn thấy nó chạy thật khi tin trạng thái hiện "⚙ Đang gọi công cụ: ...".
- Gọi skill bằng `/tên-skill`. Chỗ này CÓ chặn một trường hợp: đang ở engine OpenRouter mà gõ `/tên-skill` thì bot nhắc "⚠ Skill cần engine Claude CLI. Gửi /cli để đổi, rồi /tên-skill lại."
- Đổi engine ngay trong Telegram. Gõ `/cli` để về Claude, bot đáp "✅ Provider: Anthropic (Claude Code) - đầy đủ MCP, hỏi POS/Ads/vault được." Gõ `/or` để sang OpenRouter, bot đáp "✅ Provider: OpenRouter (`<model>`) - chat + MCP đa-model." Đổi ở đây là đổi cho cả hệ Naota, vì dashboard và bot dùng chung một cấu hình model.
- Muốn dùng `/or` thì phải đặt OpenRouter key ở trang [Models & engine](10-models-va-engine.md) trước. Chưa có key thì bot nhắc "⚠ Chưa có OpenRouter key - đặt trong Models trên dashboard trước."

## Chỉ người bạn cho phép mới dùng được bot

- Ô **Chat ID được phép** chính là danh sách cho phép. Chỉ tài khoản Telegram có ID trong đó mới nhắn được với bot. Người lạ nhắn vào sẽ nhận câu "Bạn không có quyền dùng bot Naota này."
- Để trống ô Chat ID thì ai tìm ra bot cũng dùng được. Đừng để trống, vì bot chạm được vào vault và số liệu của bạn. Luôn đặt ít nhất một Chat ID.
- Thêm người dùng chung: thêm Chat ID của họ vào ô, ngăn bằng dấu phẩy, rồi bấm **Lưu lại**. Nút **Gửi thử** gửi tin thử tới TẤT CẢ ID và báo rõ ID nào lỗi (thường do người đó chưa bấm Start).
- Mỗi người có **mạch hội thoại riêng**. Ngữ cảnh của từng Chat ID tách hẳn, không lẫn sang người khác, và hai người nhắn cùng lúc không phải đợi nhau. `/reset` và `/stop` chỉ tác động phiên của chính người gõ. Dù vậy, mọi người vẫn **chung một vault và cùng quyền**: ai cũng đọc, ghi được dữ liệu, số liệu, brain của bạn. Chỉ thêm ID của người bạn tin. Muốn tách hẳn cả dữ liệu thì dựng Naota và bot riêng cho từng người.

## Thông báo nền gửi cho ai

Nhiều người dùng chung bot thì cần biết loại thông báo nào tới máy ai. Không phải loại nào cũng gửi cho tất cả:

- **Kết quả mỗi vòng loop ở [Việc định kỳ](08-viec-dinh-ky.md)**: gửi ĐÚNG người yêu cầu loop, nếu ID đó có trong danh sách cho phép. Loop giao trong một cuộc chat trên web thì kết quả về cuộc chat đó. Không gắn với ai thì gửi **Telegram của chủ** (xem dưới danh sách này).
- **Việc Kanban chạy xong** ([Việc / Kanban](21-viec-kanban.md)): như trên, đúng người yêu cầu, không rõ thì Telegram của chủ.
- **Nhắc hẹn tới giờ**: gửi đúng chat_id đã đặt lịch. Nhắc hẹn không gắn chat_id thì gửi Telegram của chủ.
- **Loop tự tạm dừng**: Telegram của chủ.
- **Đèn báo engine chết** (bộ não không phản hồi): Telegram của chủ, mỗi đợt chết chỉ báo một lần.
- **Báo tin Zalo lọt luật** ([Kênh Zalo](12-zalo.md)): gửi chủ theo cấu hình listener, không đặt thì ID đầu tiên.

**Telegram của chủ** là ID bạn khai ở ô **Telegram của bạn (nhận báo cáo)**, và ID đó phải có trong danh sách được dùng. Danh sách chỉ có một ID thì khỏi khai. Có nhiều ID mà chưa khai thì những báo cáo không gắn với ai chỉ nằm trên web (chuông và khung Naota Core).

Nói ngắn: **kết quả công việc về đúng người giao việc**, còn **cảnh báo hệ thống thì về chủ**, không gửi cho mọi người dùng chung bot.

## Hội thoại Telegram nằm chung với lịch sử trên dashboard

Lượt hỏi đáp nào qua Telegram cũng được lưu như khi chat trên dashboard: vào lịch sử hội thoại, vào nhật ký bộ nhớ của brain, và vào vòng tự học. Trong thanh bên 🕘 Lịch sử, cuộc đến từ bot có nhãn **TG** để không lẫn với cuộc bạn mở trên web. Xem thêm [Phiên hội thoại](04-phien-hoi-thoai.md).

Hội thoại được gắn với **brain đang chọn cho phiên Telegram của bạn** (đổi bằng `/brain`), nên chỉ hiện khi dashboard đang xem đúng brain đó.

### Vì sao cuộc trò chuyện Telegram bị chia khúc

Trên dashboard bạn tự bấm "＋ Mở hội thoại mới", nên một cuộc không dài mãi. Trên Telegram thì hầu như không ai gõ `/reset`, nên để nguyên thì mỗi Chat ID sẽ dính vào một cuộc dài vô tận, mở ra đọc rất nặng. Vì vậy Naota tự **sang cuộc mới** khi:

- bạn không nhắn gì quá **12 tiếng**, hoặc
- cuộc hiện tại đã đủ dài (khoảng **100 lượt** hỏi đáp), hoặc
- bạn gõ `/reset`, đổi brain bằng `/brain`, hoặc máy chủ khởi động lại.

Điều quan trọng là việc chia khúc chỉ áp cho **bản lưu để đọc lại**, hoàn toàn **không đụng tới trí nhớ của Naota khi đang trò chuyện**. Bạn cứ nhắn tiếp, Naota vẫn nhớ mạch như cũ. Chỉ bên dashboard là thấy lịch sử chia thành từng khúc dễ đọc thay vì một khối dài.

Các khúc Telegram cũ hơn **30 ngày** được tự cất vào kho lưu để danh sách không bị ngập. Cất chứ không xoá, nội dung vẫn tìm được bằng ô tìm kiếm.

## Xem trạng thái bot

Có hai cách:

1. Trên dashboard: vào **Kênh của tôi** (nhóm **Kết nối**), đọc dòng trạng thái dưới thẻ Telegram (đã tả ở Bước 2). Đây là cách nhanh và dễ đọc nhất.
2. Trong Telegram: gõ `/status`. Bot trả về provider, model, brain đang dùng, phiên của bạn, và cho biết đang bận hay đang rảnh.

Nhóm **Hệ thống** ở đầu trang **Cấu hình** cũng hiện nhanh Telegram "Đang chạy" hay "Đang nghỉ", kèm nút sang thẳng trang **Kênh của tôi**. Cấu hình chi tiết vẫn ở **Kênh của tôi**.

## Tra nhanh các nút và ô

- **Công tắc Mở kênh** (đầu tab Telegram, trang Kênh của tôi): bật tắt bot NGAY, không cần bấm Lưu. Tắt thì token vẫn được giữ.
- **Bot token** (thẻ Telegram): token do BotFather cấp. Đã đặt rồi thì để trống nếu không muốn đổi.
- **Chat ID được phép** (thẻ Telegram): danh sách cho phép, nhiều ID ngăn bằng dấu phẩy.
- **Lưu và bật kênh** / **Lưu lại** (thẻ Telegram): lưu cấu hình rồi khởi động lại bot ngay.
- **Gửi thử** (thẻ Telegram): gửi một tin thử tới mọi ID trong danh sách. KHÔNG chứng minh bot đang nhận tin.

## Mẹo

- Đổi token hay Chat ID xong thì bấm lại **Lưu lại**. Naota tự khởi động lại bot theo cấu hình mới, không cần làm gì thêm.
- Câu trả lời quá dài thì Telegram tự tách thành nhiều tin liền nhau, đọc như thường.
- Muốn hỏi một chủ đề mới hẳn, không dính ngữ cảnh cũ, thì gõ `/reset` trước.
- Bot trả lời lan man hay bạn hỏi nhầm thì gõ `/stop` để dừng, rồi `/retry` nếu muốn hỏi lại câu vừa rồi.
- Chụp hoá đơn, danh thiếp, bảng giá rồi gửi kèm caption `/notes ...` là cách nhanh nhất đưa một thứ vào brain khi đang đứng ở cửa hàng.
- Trước khi gửi ảnh hay file, xem `/brain` đã trỏ đúng brain chưa: file vào inbox của brain đó, không phải brain mặc định.
- Telegram không hiện được bảng markdown, nên Naota đã được dặn khi trả lời qua kênh này thì viết ngắn kiểu tin nhắn, dùng đậm, nghiêng, `code` thay cho bảng.
- Trên VPS, ngoài việc đặt Chat ID cho Telegram, hãy bảo vệ dashboard bằng mật khẩu ở trang [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).

## Khi gặp trục trặc

**Dòng trạng thái báo 🔴 409.** Cùng một bot token đang chạy ở chỗ khác: một bản Naota khác, một máy khác, hay còn webhook cũ. Mỗi token chỉ được chạy ở đúng một nơi. Bot Naota tự xoá webhook khi khởi động. Nếu vẫn 409 thì tắt bản Naota kia, hoặc tạo token mới bằng BotFather. Xử lý xong thì bấm lại **Lưu lại**.

**Bấm Gửi thử thì báo thiếu token hay Chat ID.** Bạn chưa lưu đủ. Điền cả token lẫn Chat ID, bấm **Lưu và bật kênh**, rồi mới Gửi thử.

**Gửi thử được nhưng nhắn bot thì không thấy trả lời.** Test và nhận tin là hai việc khác nhau. Xem dòng trạng thái có phải 🟢 **Đang nhận tin** không. Đang ⚪ hay 🔴 thì xử lý theo dòng đó (bật lại, hoặc sửa lỗi 409).

**Nhắn bot thì bị trả lời "Bạn không có quyền dùng bot Naota này."** Chat ID đặt trong Naota không khớp tài khoản đang nhắn. Lấy lại Chat ID đúng bằng @userinfobot, dán vào ô Chat ID rồi Lưu lại.

**Tin "🤔 Naota đang xử lý…" đứng yên không đổi chữ.** Lượt đó chưa gọi công cụ nào nên chưa có gì để báo, hoặc engine đang chờ. Xong việc nó sẽ thành dòng vết (`⚙ ...` hoặc `✓ Trả lời trực tiếp`). Nếu nó kẹt mãi ở "🤔" mà không có câu trả lời nào thì lượt đó đã hỏng, xem dòng trạng thái ở trang **Kênh của tôi**.

**Gõ `/tên-skill` thì bị báo cần engine Claude CLI.** Bạn đang ở engine OpenRouter. Gõ `/cli` để về Claude rồi gọi lại skill.

**Gửi file mà Naota nói không đọc được.** Xem hai điều: file có quá 20MB không (giới hạn tải về của Telegram bot API), và có phải video hay video note không (Naota chưa xem được hai loại này, hãy gửi dạng file tài liệu hoặc gõ chữ).

**Gửi tin thoại mà Naota nói cần một bộ nghe.** Máy chưa có bộ nào chuyển giọng nói thành chữ. Nối gói ChatGPT ở trang **Models**, hoặc dán key Groq (console.groq.com, có gói miễn phí), OpenAI hay Gemini, hoặc cài **Bộ nghe offline** ở trang **Công cụ**. Không cần tắt bật lại bot.

**Naota nghe sai chữ.** Nói gần micro hơn, chậm hơn, tránh chỗ ồn. Câu quá ngắn (một hai từ) cũng dễ nghe nhầm, nói trọn một câu sẽ chuẩn hơn nhiều. Với việc tác động ra ngoài, Naota đọc lại câu nghe được rồi mới làm, nên bạn còn cơ hội sửa trước.

**Naota nói đã tạo file nhưng bạn không nhận được.** Chỉ file vừa tạo hay vừa sửa trong chính lượt đó, dưới 50MB, tối đa 10 file mỗi lượt, mới được tự đính kèm. File cũ thì bảo Naota gửi lại, nói rõ tên file.

**Ảnh cũ trong hội thoại hiện ô xám "Ảnh đã hết hạn".** Vùng cache media (`attachments/` và `inbox/`) đã dọn file quá 30 ngày hoặc vượt 300MB. Nội dung đã rút thành ghi chú `.md` thì vẫn còn nguyên.

**Đổi cấu hình rồi mà bot vẫn như cũ.** Đợi vài giây rồi tải lại trang **Kênh của tôi** để dòng trạng thái cập nhật. Vẫn không lên 🟢 thì xem [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

## Mức tiết kiệm token cũng áp cho Telegram

Mức bạn chọn ở trang Cài đặt (**Tối ưu** hay **Siêu tiết kiệm**) có hiệu lực cả trên kênh Telegram, không riêng chat trên dashboard.

Trước đây hai mức này chỉ được nối vào dashboard. Bật xong mà mỗi lượt Telegram vẫn gửi nguyên `CLAUDE.md` + `MEMORY.md`. Không có lỗi nào hiện ra, chỉ là hoá đơn token không giảm ở đúng kênh nhiều người dùng nhất.

Hai mức làm gì:

- **Tối ưu**: thay `CLAUDE.md` + `MEMORY.md` bằng phần ký ức và skill được chọn theo đúng câu bạn vừa hỏi.
- **Siêu tiết kiệm**: câu không cần tra cứu gì (hỏi đáp thường, tính toán ngắn) thì gọi model **đúng một vòng** với một gói ngữ cảnh nhỏ, không nạp bảng công cụ.

Câu cần tra cứu, cần gọi nguồn dữ liệu, hay có kèm file thì tự đi đường đầy đủ như cũ. Đường tắt chỉ nhận những lượt nó chắc chắn trả lời được. Đường tắt bị hụt (ví dụ token gói thuê bao hết hạn) cũng tự quay về đường đầy đủ, bạn vẫn có câu trả lời.

Lệnh điều khiển lịch (`huỷ lịch...`) luôn do gateway lịch xử lý, đường tắt không giành lượt đó.

## Đọc thêm

- [Models & engine](10-models-va-engine.md): chọn provider và model cho cả dashboard lẫn bot.
- [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md): nối nguồn dữ liệu để hỏi số liệu thật qua Telegram.
- [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md) và [Việc / Kanban](21-viec-kanban.md): nơi sinh ra các báo cáo nền gửi về bot.
- [Kênh Zalo](12-zalo.md): kênh còn lại, đọc và báo tin Zalo về chính bot Telegram này.
- [Quản lý tệp tin](05-quan-ly-tep-tin.md): xem file bạn gửi lên nằm ở đâu trong brain.
- [Cấu hình .env](16-cau-hinh-env.md): cấu hình nâng cao bằng file môi trường.
