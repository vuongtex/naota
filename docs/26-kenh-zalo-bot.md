# Kênh Zalo Bot

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/26-zalo-bot-channel.md)*

Bạn hỏi được Naota ngay trên Zalo, không cần mở dashboard, cũng không cần cài Telegram. Nhắn cho một bot Zalo riêng như nhắn cho một người, Naota trả lời bằng đúng bộ não và bộ nhớ đang chạy trên máy hay VPS của bạn.

Kênh này dùng **API chính thức** của Zalo, nên không có nguy cơ bị khoá tài khoản.

## Phân biệt với hai chỗ Zalo khác trong Naota

Naota có ba chỗ liên quan tới Zalo. Đọc qua một lần là khỏi phải đoán:

- **Kênh Zalo Bot** (trang này): nằm ở trang Kênh của tôi, là một bot riêng, để **bạn** nhắn cho Naota.
- [Chatbot](25-chatbot.md): nằm ở trang Chatbot, là một bot riêng mang tên một Agent, để **khách** nhắn cho Naota.
- [Zalo Agent MCP](12-zalo.md): nằm ở trang Kết nối dữ liệu, dùng chính tài khoản Zalo của bạn, để Naota **làm thay bạn**.

Hai chỗ đầu dùng API chính thức, an toàn, nhưng chỉ thấy những gì người ta nhắn thẳng cho bot. Chỗ thứ ba đăng nhập bằng tài khoản thật của bạn, nên đọc được hội thoại và nhắn được cho bất kỳ ai, đổi lại tài khoản có thể bị hạn chế hay bị khoá.

Dùng cả ba cùng lúc cũng được, chúng không ảnh hưởng nhau.

## Lấy token cho bot

1. Mở app Zalo, tìm Official Account **Zalo Bot Manager**.
2. Trong khung chat với nó, chọn **Tạo bot**.
3. Đặt tên bot. Tên **phải bắt đầu bằng chữ "Bot"**, ví dụ "Bot Naota Của Tôi".
4. Zalo gửi token cho bạn qua tin nhắn, có dạng `123456789:abc-xyz`.

Token này **không hết hạn** cho tới khi bạn tự đặt lại trong Zalo Bot Manager. Hãy giữ kín, vì ai có token là điều khiển được bot.

## Bật kênh

1. Mở dashboard, vào nhóm **Kết nối**, chọn **Kênh của tôi**.
2. Kéo xuống thẻ **Zalo**.
3. Dán token vào ô **Token của bot**.
4. **Để trống ô "ID được phép".** Bấm **Lưu và bật kênh**.
5. Mở Zalo trên điện thoại, tìm đúng bot vừa tạo, nhắn cho nó một câu bất kỳ.
6. Bot trả lời kèm một **mã ghép nối** 4 chữ số.
7. Quay lại thẻ Zalo trên dashboard. Sẽ có khối **Người đang đợi bạn duyệt**, ghi tên Zalo của bạn và đúng mã đó. Bấm **Đồng ý**.
8. Nhắn lại cho bot. Lần này Naota trả lời thật.

### Vì sao phải đi đường vòng như thế

Zalo không có cách nào để bạn tự xem id Zalo của mình, và id đó là một chuỗi kiểu `6ede9afa66b88fe6d6a9`, không phải con số dễ đọc. Vì thế Naota làm ngược lại: ai nhắn cho bot thì hiện lên dashboard kèm **tên Zalo thật**, bạn chỉ bấm một nút.

Mã ghép nối giúp bạn chắc đang cho phép đúng người khi có hai người trùng tên. Hỏi họ đọc mã trong tin bot vừa gửi rồi so lại.

### Để trống ô ID được phép nghĩa là CHƯA AI được phép

Ở chỗ này Naota **cố ý làm khác Telegram**, đừng thấy lạ.

Bên [Telegram](11-telegram.md), để trống ô Chat ID nghĩa là ai tìm ra bot cũng dùng được, nên tài liệu phải dặn đừng để trống. Bên Zalo, để trống nghĩa là **chưa ai được phép**, ai nhắn tới cũng vào hàng chờ.

Nếu không làm vậy, chính các bước hướng dẫn ở trên sẽ tạo ra một bot mà ai cũng chạm được vào brain của bạn, trong quãng từ lúc bật bot tới lúc bạn bấm Đồng ý.

## Qua Zalo dùng được những gì

Gần như mọi thứ của Telegram: hỏi số liệu qua MCP, đọc và ghi file trong brain, gọi skill, giao việc nền, đặt nhắc hẹn. Engine nào cũng dùng được, vì công cụ đi qua MCP Hub chứ không gắn với riêng bộ não nào.

Các lệnh gõ nhanh (`/status`, `/reset`, `/stop`, `/model`, `/brain`, `/notes`...) cũng dùng được. Có điều **Zalo không hiện menu lệnh** như Telegram, nên bạn phải tự gõ.

Kết quả việc nền và nhắc hẹn đặt từ Zalo sẽ **tự quay về đúng khung chat Zalo đó**, không sang Telegram.

### Ra lệnh bằng ghi âm

Giữ nút micro trong Zalo, nói, rồi thả tay. Naota chép câu đó thành chữ và làm y như bạn gõ.

**Phải có một bộ nghe**, tức thứ chuyển giọng nói thành chữ. Có thể là gói ChatGPT đã nối ở trang **Chọn Models**, một API key Groq ([console.groq.com](https://console.groq.com), có gói miễn phí), OpenAI hay Gemini dán ở trang **Chọn Models**, hoặc **Bộ nghe offline** cài ở trang **Plugin**, mục **Phần mềm trên máy**. Chưa có bộ nào mà gửi tin thoại thì Naota nói rõ là cần bộ nghe, không im lặng. Có rồi là dùng ngay, không cần tắt bật lại bot.

Đây là **chung các bộ nghe với kênh Telegram**: cài một lần, cả hai kênh đều nghe được.

Thêm vài điều:

- **Việc tác động ra ngoài thì Naota hỏi lại trước.** Gửi tin, đăng bài, đặt lịch, tiêu tiền, sửa file: Naota mở đầu bằng "Em nghe: ..." rồi đợi bạn xác nhận. Hỏi số liệu, tra cứu, tóm tắt thì làm luôn.
- **File ghi âm không lưu vào brain.** Nghe xong chỉ giữ chữ.
- Không nghe ra chữ, file quá lớn, hay mọi bộ nghe đều lỗi thì bot nói rõ lý do. Không có trường hợp nào bot im.
- **Rủi ro riêng của Zalo:** Zalo chưa công bố cấu trúc dữ liệu của tin thoại, nên có thể Naota không tìm ra đường dẫn file ghi âm trong tin Zalo gửi về. Khi đó bot nói thẳng là không tải được file, và máy chủ ghi một dòng `[zalo voice] không tìm ra đường dẫn file thoại trong payload` kèm mẫu dữ liệu. Gửi dòng đó cho người phát triển là sửa được ngay. Telegram không có rủi ro này vì cấu trúc dữ liệu đã công bố rõ.

### Gửi file cho bot (PDF, Word, Excel, video)

Ảnh, sticker và tin thoại thì Zalo chuyển cho bot bình thường. Còn **file tài liệu và video thì Zalo chưa có loại tin riêng cho bot**. Zalo gửi về một sự kiện tên `message.unsupported.received`, và theo tài liệu của Zalo thì sự kiện này không chứa nội dung.

Naota lo cả hai trường hợp:

- **Zalo có gửi kèm đường dẫn file:** Naota tải file về hộp thư của brain (tối đa 20MB) và đọc luôn nội dung PDF, Word (.docx), Excel (.xlsx) và file chữ (.txt, .csv, .md...). Gửi file kèm một câu hỏi là Naota trả lời dựa trên file đó. Ảnh gửi dưới dạng file thì được xử lý như ảnh.
- **Zalo không gửi kèm gì:** bot nói thẳng là chưa nhận được nội dung, nhờ bạn dán chữ hay gửi ảnh chụp. Trước đây gặp trường hợp này bot im lặng.

Muốn biết Zalo đang gửi gì cho bot của bạn: gửi thử một file rồi xem log máy chủ. Có dòng `[zalo file] no file link in the payload of ...` nghĩa là Zalo không gửi kèm đường dẫn, và dòng đó in luôn mẫu dữ liệu Zalo gửi về. Nếu trong mẫu có đường dẫn mà Naota chưa nhận ra thì gửi dòng đó cho người phát triển.

Cần gửi qua lại file tài liệu thường xuyên thì hiện có hai đường chắc hơn: [Telegram](11-telegram.md), hoặc [Zalo cá nhân](12-zalo.md) (đọc được PDF, Word, Excel khách gửi).

Với bot của chủ, người **chưa được cho phép** gửi gì cũng không được tải về. Naota chỉ tải ảnh, tin thoại và file từ những chat đã có trong danh sách được phép.

## Bốn điểm Zalo kém hơn Telegram

Nói trước để bạn không tưởng là lỗi.

**Không có tin trạng thái.** Zalo không cho sửa hay xoá tin đã gửi, nên Naota không thể hiện dòng "đang gọi công cụ..." rồi cập nhật dần như Telegram. Trong lúc chờ bạn chỉ thấy chấm "đang nhập". Bù lại, cuối câu trả lời có một dòng vết kiểu `⚙ pos_statistics · Read · 8s`, cho biết lượt đó đã dùng công cụ nào.

**Không gửi được file tài liệu.** Zalo Bot chưa có API gửi tài liệu, nên PDF, bảng tính, .docx không đi qua kênh này được. Naota sẽ nói thẳng là chưa gửi được và đưa đường dẫn trong brain để bạn tự mở, chứ không lặng lẽ bỏ file. Ảnh thì đang thử nghiệm.

**Mỗi tin tối đa 2000 ký tự** (Telegram là 4096). Câu trả lời dài được tự tách thành nhiều tin liền nhau.

**Không có nút bấm.** Khi phải hỏi lại một thông số, Naota chuyển thành câu hỏi kèm danh sách đánh số, bạn nhắn lại con số.

## Nút Gửi thử

Bấm **Gửi thử** để gửi một tin thử tới mọi ID đã cho phép. Nó cho thấy token và Chat ID đúng, **không** cho thấy bot đang nhận tin. Muốn biết bot có nhận tin không thì đọc dòng trạng thái, phải là **Đang đón tin**.

## Khi gặp trục trặc

**Dán token xong thì báo "Token không hợp lệ (Zalo Bot từ chối)".** Xem có phải bạn dán nhầm token Telegram không. Hai kênh dùng hai token khác nhau hoàn toàn.

**Nhắn cho bot mà không thấy gì.** Xem dòng trạng thái dưới thẻ Zalo. Nếu đã là "Đang đón tin" mà bot vẫn im, xem khối **Người đang đợi bạn duyệt**: rất có thể bạn chưa bấm Đồng ý cho chính mình.

**Bot cứ trả lời một câu xin mã ghép nối.** Đúng là bạn chưa được cho phép. Vào dashboard bấm Đồng ý rồi nhắn lại.

**Bot báo lỗi hạn mức.** Zalo chưa công bố con số hạn mức nào. Gặp lỗi 429 thì Naota tự nghỉ một phút rồi thử lại, và hiện lỗi ở dòng trạng thái.

**Bot báo xanh nhưng không trả lời ai.** Xem log máy chủ, tìm dòng `[zalo getUpdates] khuôn phản hồi lạ`. Zalo chưa công bố cấu trúc phản hồi của `getUpdates`, nên Naota chấp nhận nhiều dạng và báo khi gặp dạng chưa biết. Gửi dòng đó cho người phát triển là sửa được nhanh.

## Đọc thêm

- [Kênh Telegram](11-telegram.md): kênh còn lại, nhiều tính năng hơn nhưng người Việt ít dùng.
- [Chatbot](25-chatbot.md): bot cho KHÁCH nhắn, cũng chạy được trên Zalo.
- [Zalo Agent MCP](12-zalo.md): đăng nhập tài khoản Zalo cá nhân để Naota làm thay bạn.
- [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md): nơi sinh ra các báo cáo nền gửi về kênh này.
