# 30 - Discord và Lark/Feishu

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/30-discord-lark.md)*

Bạn có thể trò chuyện với Naota ngay trong Discord và trong Lark (Feishu là bản Lark dành cho Trung Quốc). Cả hai là **kênh admin**: người nhắn chính là bạn, có đủ quyền như trên dashboard (brain, công cụ, việc nền). Cài đặt nằm ở trang **Kênh của tôi**, mỗi kênh có một tab riêng.

Còn bot tiếp **khách hàng** thì nằm ở trang **Chatbot**, là chuyện khác. Lark đã có ở đó (xem [Bot khách hàng trên Lark](#bot-khách-hàng-trên-lark)), Discord thì chưa.

So sánh nhanh hai kênh:

- **Cách nối**: Discord dùng Gateway, Lark dùng kết nối dài. Cả hai đều do Naota tự mở kết nối, nên **không cần tên miền**.
- **Cần chuẩn bị**: Discord cần một bot token. Lark cần App ID và App Secret của một app tự dùng.
- **Trong nhóm**: Discord trả lời khi bot được @nhắc hoặc khi bạn reply tin của bot. Lark trả lời khi bot được @nhắc.
- **File**: cả hai gửi và nhận được ảnh lẫn tài liệu. Discord gửi đi tối đa 10 MB.
- **Tin thoại**: cả hai đều chép thành chữ, miễn có một bộ nghe (gói ChatGPT, key Groq/OpenAI/Gemini, hoặc bộ nghe offline).
- **Lệnh**: Discord dùng `!stop`, `!new`... vì dấu `/` để dành cho lệnh riêng của Discord. Lark nhận cả `/stop` lẫn `!stop`.

Mặc định cả hai kênh đều **khoá**: chưa cho phép ai thì không ai dùng được. Người lạ nhắn cho bot sẽ nhận một mã ghép nối 4 số, mã đó cũng hiện ở tab của kênh, bạn bấm **Đồng ý** là xong. Không phải tự đi tra ID.

---

## Discord

### Bước 1: Tạo bot (làm một lần, mất khoảng 3 phút)

1. Vào [discord.com/developers/applications](https://discord.com/developers/applications), bấm **New Application** và đặt tên, ví dụ "Naota".
2. Mở mục **Bot**, bấm **Reset Token** rồi chép token. Token chỉ hiện đúng một lần, mất thì reset lại.
3. Mở mục **OAuth2**, chọn **URL Generator**. Tick scope **bot**, sau đó tick các quyền **View Channels**, **Send Messages**, **Read Message History**, **Attach Files**. Mở đường link vừa tạo để mời bot vào server của bạn.

Không phải bật **Message Content Intent** hay intent đặc quyền nào. Naota chỉ đọc tin nhắn riêng gửi cho bot và tin có @nhắc bot. Hai loại tin này Discord vẫn gửi đủ nội dung dù không có intent đó.

### Bước 2: Nối với Naota

1. Ở trang **Kênh của tôi**, mở tab **Discord**, dán token vào ô **Token của bot** rồi bấm **Lưu và bật kênh**.
2. Nhãn cạnh tên kênh đổi thành **Đang chạy**.
3. Trên Discord, nhắn riêng cho bot một câu (bạn phải chung ít nhất một server với bot). Bot gửi lại một mã ghép nối, và tab Discord hiện tên bạn kèm đúng mã đó. Bấm **Đồng ý**.
4. Bấm **Gửi thử** để chắc chiều từ Naota gửi đi cũng chạy.

Trong một kênh của server, gõ `@Naota câu hỏi`. Naota trả lời ngay bên dưới, dưới dạng reply tin của bạn. Mọi người nói chuyện với nhau mà không ai @nhắc bot thì Naota không xen vào.

### Khi Discord gặp trục trặc

- **"Discord từ chối bot token"**: token sai, hoặc bạn đã bấm Reset Token sau khi chép. Reset lại, dán token mới rồi bấm **Lưu lại**.
- **"Bot đang xin một intent chưa được bật"**: bản Naota này không gặp lỗi đó. Nếu thấy thì bạn đang chạy bản cũ.
- **Gửi thử báo không mở được tin nhắn riêng**: người được cho phép phải chung một server với bot, và không chặn tin nhắn riêng từ thành viên server.
- **Bot không lên tiếng trong kênh**: vai trò của bot thiếu quyền **View Channels** hay **Send Messages** ở kênh đó. Kiểm tra trong phần cài đặt quyền của kênh.

---

## Lark / Feishu

Lark (open.larksuite.com) và Feishu (open.feishu.cn) là hai nền tảng riêng: app tạo ở bên này không có ở bên kia. Doanh nghiệp ngoài Trung Quốc đại lục hầu như đều dùng **Lark**, nên ô **Bản Lark** chọn sẵn Lark.

### Bước 1: Tạo app (làm một lần, mất khoảng 5 phút)

1. Mở trang dành cho nhà phát triển: [open.larksuite.com/app](https://open.larksuite.com/app) nếu dùng Lark, [open.feishu.cn/app](https://open.feishu.cn/app) nếu dùng Feishu. Bấm **Create Custom App** và đặt tên.
2. Ở mục **Add features**, thêm **Bot**.
3. Ở mục **Permissions & Scopes**, thêm các quyền: đọc tin nhắn riêng gửi cho bot, đọc tin có @nhắc bot trong nhóm, gửi tin với tư cách bot, và đọc file trong tin nhắn. Gõ `im:message` và `im:resource` để tìm cho nhanh.
4. Ở mục **Credentials & Basic Info**, chép **App ID** (bắt đầu bằng `cli_...`) và **App Secret**.

### Bước 2: Nối với Naota, sau đó bật nhận sự kiện

Làm đúng thứ tự: trang quản lý của Lark chỉ cho lưu chế độ "kết nối dài" khi đang có một kết nối mở sẵn, vì vậy phải bật Naota trước.

1. Ở trang **Kênh của tôi**, mở tab **Lark**. Chọn **Bản Lark** (Lark hoặc Feishu), dán **App ID** và **App Secret**, bấm **Lưu và bật kênh**. Nhãn đổi thành **Đang chạy**.
2. Quay về trang quản lý app, mở mục **Events & Callbacks**. Ở phần cách nhận sự kiện, chọn **Receive events through persistent connection** (nhận qua kết nối dài) rồi lưu. Bấm **Add Events** và thêm sự kiện **Message received** (`im.message.receive_v1`).
3. Ở mục **Version Management & Release**, tạo một phiên bản rồi phát hành. Công ty có quản trị viên thì cần người đó duyệt.
4. Trong Lark, tìm bot theo tên và nhắn riêng một câu. Bot gửi mã ghép nối, tab Lark hiện bạn kèm mã đó, bấm **Đồng ý**.

Muốn dùng trong nhóm thì thêm bot vào nhóm rồi gõ `@Naota câu hỏi`. Naota trả lời ngay dưới tin đó. Lark không có dấu "đang nhập" cho bot, nên trong lúc làm Naota thả một biểu tượng cảm xúc "đang làm" lên câu hỏi của bạn.

### Bot khách hàng trên Lark

Một bot ở trang **Chatbot** có thể tiếp khách trên Lark hoặc Feishu. Mọi cuộc chat đổ về tab **Hội thoại** chung, và bạn tiếp quản được khi cần người thật.

1. Tạo một app **riêng** cho bot (làm lại Bước 1 với tên khác). Đừng dùng chung app với kênh admin: Lark chia tin ngẫu nhiên giữa các kết nối của cùng một app, và Naota cũng không nhận app đó.
2. Ngoài các quyền ở Bước 1, nên cấp thêm:
   - đọc **mọi tin trong nhóm**, không chỉ tin gọi tên bot, nếu muốn bot tự theo dõi nhóm;
   - đọc **thông tin người dùng** (contact) và **thông tin nhóm** (`im:chat`), để tab Hội thoại hiện tên khách, tên nhóm thay cho mã `ou_...`. Thiếu hai quyền này bot vẫn chạy, chỉ là hiện mã.
3. Ở trang **Chatbot**, vào **Kênh**, thêm tài khoản kênh **Lark**. Dán **App ID** và **App Secret**, giữa hai cái là một dấu cách: `cli_... SECRET`. Naota tự nhận ra app thuộc Lark hay Feishu. Muốn chỉ rõ thì thêm chữ `feishu` (hoặc `lark`) ở cuối.
4. Tạo bot ngay trên trang đó, gắn tài khoản vừa thêm, rồi bật bot. Sau đó làm Bước 2 ở trên trong trang quản lý app: chọn kết nối dài, thêm sự kiện `im.message.receive_v1`, phát hành phiên bản.

### Khi Lark gặp trục trặc

- **"Lark từ chối App ID / App Secret"**: chép thiếu ký tự, hoặc chọn sai nền tảng (app Lark mà ô Bản Lark để Feishu, hay ngược lại).
- **Báo Đang chạy mà nhắn không có trả lời**: chưa thêm sự kiện `im.message.receive_v1`, chưa chọn nhận sự kiện qua kết nối dài, hoặc chưa phát hành phiên bản mới sau khi đổi quyền. Lần nào đổi quyền cũng phải phát hành lại.
- **"Lark từ chối kết nối ... too many connections"**: app đó đang được một máy Naota khác kết nối. Mỗi app chỉ nên gắn với một Naota.
- **Gửi thử báo "người này chưa thấy được bot"**: phạm vi phát hành của app chưa có người đó. Sửa phần phạm vi người dùng lúc phát hành.
