# Bắt đầu & thiết lập lần đầu

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/01-getting-started.md)*

Trang này dẫn bạn từ lần đầu mở Naota cho tới lúc Naota sẵn sàng trò chuyện: tạo tài khoản admin, chọn nhà cung cấp AI làm "bộ não", chọn model, và xem trạng thái hệ thống ở trang Tuỳ chỉnh.

## Naota là gì

NAOTA là một lớp điều hành AI chạy trên máy hoặc VPS của bạn. Bộ não là nhà cung cấp AI mà bạn nối vào: Claude Code, ChatGPT (qua Codex), Antigravity CLI, OpenRouter, OpenAI API, Anthropic API, Google Gemini, Groq hoặc Ollama Cloud. Bộ cài đặt lần đầu **chọn sẵn** Claude Code vì đó là lựa chọn được khuyên dùng, chứ Naota không bị khoá vào nhà cung cấp nào.

Để dùng được, Naota cần 3 thứ:

1. Một tài khoản admin (để chặn người lạ; bắt buộc khi chạy công khai trên VPS).
2. Một nhà cung cấp AI mà bạn đã đăng nhập, hoặc đã dán API key.
3. Một model chính lo việc trả lời hội thoại.

Lần đầu mở app, một bộ cài đặt (wizard) hiện ra và dẫn bạn qua đúng 3 việc này. Mọi thứ đặt ở đây đều đổi lại được sau, trong các trang quản lý.

## Mở ở đâu

- Trên máy cá nhân: mở trình duyệt, vào `http://localhost:7777` (cổng mặc định là 7777).
- Trên VPS hoặc Docker: dùng địa chỉ nhà cung cấp cấp cho bạn, ví dụ `http://<ip-vps>:7777`, hoặc link HTTPS dạng `https://<app>.<vps>.hstgr.cloud`.

Thiết lập xong, các mục liên quan nằm trên thanh điều hướng bên trái. Thanh này là một cột liền, chia thành vài khúc có tên nhỏ ở trên (Đội ngũ, Kiến thức, Các kết nối, Cấu hình). Các trang ít dùng nằm trong menu **Nâng cao** ở chân thanh:

- Nhóm Cấu hình, mục **Chọn Models**: đổi model chính, đăng nhập hay ngắt các nhà cung cấp (xem [Models & engine](10-models-va-engine.md)).
- Nhóm Cấu hình, mục **Tuỳ chỉnh**: bốn tab Cơ bản, Tiếng nói, Avatar, Đã dùng bao nhiêu.
- Chân thanh, nút **Có gì mới** cạnh số phiên bản: xem bản mới và cập nhật.
- Menu Nâng cao, mục **Link gửi người khác**: xem, sao chép và thu hồi các liên kết công khai.
- Nhóm Cấu hình, mục **Tài khoản của bạn**: đổi mật khẩu, đăng xuất, tắt đăng nhập (xem [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md)).

## Thiết lập từng bước

### Bước 1: Mở app, gặp bộ cài đặt

Mở `http://localhost:7777` (hoặc địa chỉ VPS của bạn). Lần đầu, khi chưa có tài khoản, Naota hiện cửa sổ **Chào mừng tới Naota** với 3 mục đánh số sẵn.

Chạy trên máy cá nhân (localhost) thì mục mật khẩu là tuỳ chọn, để trống cũng được. Chạy công khai (VPS, Docker) thì Naota bắt bạn đặt tên đăng nhập và mật khẩu mới cho đi tiếp; khi đó ngay dưới nút có dòng nhắc "Máy chủ công khai thì ai cũng vào được, nên bạn cần đặt tên đăng nhập và mật khẩu (ít nhất 8 ký tự). Vào xong, bật thêm 2FA cho chắc."

### Bước 2: Đặt tên cho Workspace

Ở mục **1. Tên NAOTA của bạn**, gõ tên hiển thị vào ô **Tên hiện ra** (ví dụ tên cửa hàng hay tên bạn). Để trống thì Naota dùng tên mặc định "NAOTA". Đây chỉ là nhãn hiển thị, đổi lúc nào cũng được.

### Bước 3: Tạo admin

Trong mục **2. Tài khoản quản trị**:

1. Gõ tên tài khoản vào ô **Tên đăng nhập** (gợi ý mặc định là `admin`).
2. Gõ mật khẩu vào ô **Mật khẩu**, dài ít nhất 8 ký tự.
3. Naota chạy công khai thì làm bước này **ngay sau khi deploy**, rồi bật xác thực 2 lớp (2FA) ở trang **Tài khoản của bạn** (xem phần "Máy chủ công khai: tạo admin sớm, bật 2FA" bên dưới).

Trên máy cá nhân, để trống mật khẩu thì Naota không tạo tài khoản, và ai mở link máy này cũng dùng được. Chỉ nên để trống khi máy chỉ có mình bạn dùng.

### Bước 4: Chọn bộ não (nhà cung cấp AI)

Ở mục **3. Chọn model AI**, chọn một trong ba thẻ:

- **🧠 Claude Code** (chọn sẵn). Trên thẻ ghi: "Dùng gói Claude bạn đang trả tiền, không mua thêm gì. Mạnh và đủ tính năng nhất." Cần đăng nhập gói Claude một lần, không cần API key.
- **💬 ChatGPT (gói bạn đang dùng)**. Trên thẻ ghi: "Dùng luôn gói ChatGPT Plus hay Pro bạn đang có. Hợp với người đã quen dùng ChatGPT." Cần đăng nhập ChatGPT ở trang Models.
- **🌐 OpenRouter**. Trên thẻ ghi: "Nhiều model AI rẻ gom một chỗ, dùng bao nhiêu trả bấy nhiêu. Dán API key là chạy, khỏi đăng nhập." Cần dán API key OpenRouter (dán ngay, hoặc để sau ở Models).

Chọn cái nào cũng ra một Naota đủ chức năng: cả ba đều gọi được kho Kết nối (MCP), đọc và ghi file trong brain, chạy skill, giao việc và tạo loop. Chỗ khác nhau là **chạy lệnh máy**, việc chỉ các engine CLI (Claude Code, Codex, Antigravity CLI) làm được. Wizard chỉ hiện 3 thẻ cho gọn. Vào trang **Models** còn có Antigravity CLI, OpenAI API, Google Gemini, Anthropic API, Groq và Ollama, đổi lúc nào cũng được.

Chọn **OpenRouter** thì một ô nhập **OpenRouter API key** hiện ra, bạn dán key ngay hoặc để trống rồi dán sau ở trang Models. Dưới danh sách còn một dòng gợi ý thay đổi theo thẻ bạn chọn, ví dụ chọn ChatGPT thì gợi ý "Sau khi vào: mở **Chọn Models**, bấm Đăng nhập bằng ChatGPT.".

Mục cuối là **4. Giờ theo nơi ở**, chọn sẵn theo múi giờ của máy bạn đang mở. Naota dùng nó để hiểu hôm nay, hôm qua, ngày mai, đặt giờ nhắc hẹn và chốt khoảng ngày khi lấy số liệu báo cáo. Chạy trên VPS thì đồng hồ máy chủ thường là UTC, nên hãy kiểm lại ô này cho đúng nơi bạn sống. Dòng bên dưới cho biết giờ ở đó lúc này để bạn so.

Bấm **Bắt đầu dùng Naota →** để lưu và vào app. Wizard cũng đặt luôn một model mặc định cho nhà cung cấp bạn chọn: `sonnet` cho Claude Code, `gpt-5.5` cho ChatGPT, `openai/gpt-4o-mini` cho OpenRouter. Đổi lại ở trang Models lúc nào cũng được.

### Bước 5: Nối Claude làm bộ não

Nếu bạn chọn Claude Code, đây là bước quan trọng nhất. Wizard chỉ lưu lựa chọn nhà cung cấp; việc nối Claude làm ở trang **Models** (nhóm **Cấu hình**):

1. Vào mục **Chọn Models** trên thanh bên trái.
2. Tìm thẻ **Claude Code**. Lúc đầu thẻ ghi "○ Chưa vào tài khoản".
3. Gõ một cái tên vào ô **Tên tài khoản** cho khỏi lẫn về sau, rồi bấm **Nối Claude**. Naota tự chạy lệnh `claude setup-token`.
4. Naota hiện một đường link. Mở link đó (trong tab mới) để đăng nhập ở claude.ai.
5. Đăng nhập xong mà trang hiện một mã, dán mã đó vào ô **Mã nhận được dán vào đây** rồi bấm **Gửi mã**. Trên máy có trình duyệt, trang có thể không hiện mã nào: cứ quay lại Naota, thẻ tự xong sau vài giây.
6. Xong thì Naota lưu token (đã mã hoá), và trạng thái thẻ đổi thành "● Kết nối xong".

Bạn không phải nhập API key. Token này dùng được **1 năm** (Anthropic đặt hạn đó), và không bao giờ bị đăng xuất giữa chừng như kiểu đăng nhập cũ. Gần hết hạn, Naota nhắc trong chuông; bấm **Làm token mới** trên thẻ và đăng nhập thêm một lần là có thêm một năm. Cách này chạy được cả trên VPS không có màn hình.

Đã có token làm ở máy khác bằng lệnh `claude setup-token` (bắt đầu bằng `sk-ant-oat01-`)? Bấm nút nhỏ **Dán mã token**, dán vào rồi bấm **Lưu mã token**. Trên **Windows** không có bước tự động: mở terminal, gõ `claude setup-token`, rồi dán token vào thẻ theo cách này.

Nút **↻ Kiểm lại** trên thẻ để nạp lại trạng thái khi chưa nối. Nút **Gỡ** để ngắt Claude khỏi Naota, và Naota quên luôn token. Lệnh `claude auth login --claudeai` trong terminal của máy chủ vẫn dùng được như một đường lui, nhưng đó là kiểu đăng nhập cũ, có thể hết hạn giữa chừng.

Engine Claude của Naota chạy qua **Claude Agent SDK**, nhưng SDK vẫn gọi tới `claude` CLI trên máy. Vì vậy máy chạy Naota phải cài sẵn `claude` thì đăng nhập và MCP gốc mới chạy.

### Bước 6: Chọn model trả lời và model cho việc nền

Đăng nhập xong thì vào trang **Models** để kiểm và chọn model:

- Phần **◆ Main Model** hiện model đang dùng cho hội thoại. Bấm **Thay model ▾** để chọn model khác.
- Phần **◆ Providers** liệt kê **mười** nhà cung cấp: Claude Code, OpenAI OAuth (ChatGPT), xAI Grok Build CLI, Google Antigravity CLI, OpenRouter, Anthropic (API), OpenAI (ChatGPT API), Google Gemini (API), Groq (API), Ollama Cloud. Thẻ nào cần key thì có ô dán key, kèm nút **Nối vào** / **Thay key** / **Gỡ**.
- Phần **◆ Model chạy ngầm** (dòng phụ "việc lặp lại · bảng việc · lời nhắc · tự học") cho chọn một model rẻ cho các việc chạy nền để đỡ tốn hạn mức. Chưa đổi thì dòng trạng thái ghi "Mặc định của Claude Code". Bấm **Thay model ▾** để chọn, **Về mặc định** để trả lại. Chọn nhà cung cấp chưa nối thì thẻ cảnh báo "⚠ nhà cung cấp này chưa kết nối - việc nền sẽ tự dùng lại Claude".
- Phần **◆ Suy nghĩ** (reasoning) đặt mức suy nghĩ khi trả lời: **Tắt**, **Thấp**, **Vừa**, **Cao**. Mặc định là Tắt (trả lời nhanh).

Việc nền chạy được bằng cả nhà cung cấp API, không riêng Claude. Chỗ khác thật sự nằm ở đây: Claude Code và Codex đọc, ghi file thẳng trong brain và chạy được lệnh máy; còn các model API đọc, ghi qua công cụ vault của Naota và không chạy lệnh máy, nên hợp với việc đọc, tổng hợp và ghi chép.

Chi tiết từng nhà cung cấp và model xem [Models & engine](10-models-va-engine.md).

## Bốn tab của trang Tuỳ chỉnh

Mở **Tuỳ chỉnh** (nhóm **Cấu hình** trên thanh bên). Trang có bốn tab: **Cơ bản**, **Tiếng nói**, **Avatar**, **Đã dùng bao nhiêu**. Tài khoản của bạn là mục riêng trong nhóm Cấu hình, Link gửi người khác nằm trong menu Nâng cao, còn phần cập nhật nằm ở trang **Có gì mới**. Trên điện thoại, vuốt ngang hàng tab để xem các tab phía sau.

### Tab Cơ bản, phần Tình trạng máy

Dòng phụ: "Xem máy đang ra sao, và đi nhanh tới các phần cài đặt sâu hơn". Có bốn ô trạng thái:

- **Engine**: nhãn nhà cung cấp đang làm model chính, ví dụ "Claude Code", "OpenRouter", "Google Gemini (API)".
- **Model**: model chính đang dùng, hoặc "Mặc định".
- **Workspace**: tên workspace bạn đặt ở wizard.
- **Telegram**: "Đang chạy" hoặc "Đang nghỉ" (xem [Kênh Telegram](11-telegram.md)).

Phía dưới là hai lối tắt: **Chọn Models** và **Kênh của tôi**.

### Tab Cơ bản, phần Giao diện và bộ não

Dòng phụ: "Độ mượt của đồ thị và cách sắp dữ liệu". Có ba thẻ.

**Thẻ Sơ đồ bộ não** cho biết đồ thị tri thức đang chạy hay đang tắt.

- Bấm **Ẩn sơ đồ** để máy nhẹ nhất; khi đang tắt, nút đổi thành **Hiện sơ đồ**.
- Màn hình hẹp (dưới 860px, tức điện thoại) thì Naota tự vào chế độ nhẹ: đồ thị dừng chạy dù công tắc đang bật. App vẫn mở ở màn Naota như trên máy tính; màn đó đã có sẵn ô chat, chỉ khác là không vẽ khoang não.

Đọc thêm về đồ thị ở [Đồ thị tri thức](03-do-thi-tri-thuc.md).

**Thẻ Chuẩn hóa bộ não** gom các thư mục `agents`, `workflows`, `memory`, `skills` của brain đang chọn về một cấu trúc phẳng thống nhất. Bấm **Chuẩn hóa bộ não đang chọn** để chạy.

Việc này an toàn: chỉ di chuyển khi thư mục đích chưa có, không ghi đè, chạy lại nhiều lần cũng không sao (ví dụ chuyển `Naota/agents` sang `agents`, `Memory` sang `memory`). Chạy xong, Naota báo đã di chuyển gì, hoặc "Bộ não đã đúng cấu trúc.".

**Thẻ Dấu cho biết ảnh do AI làm** cho biết ảnh Naota tạo ra luôn mang dấu nguồn gốc (Content Credentials, chuẩn C2PA). Nhãn góc phải là "Luôn giữ".

- Ảnh mang sẵn dấu ghi rằng ảnh do AI sinh ra. Facebook đọc dấu này để gắn nhãn "Nội dung do AI tạo" lên bài.
- Không có nút gỡ dấu: Luật Trí tuệ nhân tạo (Luật 134/2025, Điều 7 và Điều 11) cấm gỡ hay làm hỏng dấu này. Máy nào trước đây đã chọn gỡ dấu thì từ bản 1.161.0 cũng giữ dấu như mọi máy.
- Chữ tác giả `vuong.ai` chỉ được ghi vào ảnh không có dấu C2PA, để không làm hỏng chữ ký của dấu. Khi đăng ảnh, bạn vẫn nên ghi rõ ảnh do AI tạo.

### Tab Cơ bản, phần Ngôn ngữ và giờ địa phương

Khối **NGÔN NGỮ VÀ GIỜ ĐỊA PHƯƠNG** có hai ô: **Ngôn ngữ màn hình** và **Giờ theo nơi ở**.
- Ô ngôn ngữ chỉ đổi chữ trên màn hình. Naota luôn trả lời đúng thứ tiếng bạn viết; muốn lúc nào cũng nhận một thứ tiếng thì dặn Naota một lần là nó nhớ (từ 15/11/2026 không còn ô "Naota trả lời bằng").
- Đổi múi giờ là lưu ngay. Từ lượt chat kế tiếp, Naota dùng giờ mới cho hôm nay, hôm qua, ngày mai, nhắc hẹn và báo cáo.
- Ô múi giờ có nhóm **Gợi ý** ở đầu (múi đang chọn, múi của máy bạn và vài múi hay dùng), bên dưới là toàn bộ danh sách xếp theo độ lệch UTC.
- Một nhắc hẹn lặp lại đã lên lịch trước khi đổi có thể chạy theo giờ cũ đúng một lần rồi mới theo giờ mới.

### Tab Tiếng nói, và phần thương hiệu ở tab Cơ bản

Tab **Tiếng nói** chỉ còn một thẻ cho cuộc gọi bằng giọng. Ô nào cũng tự lưu ngay, không có nút Lưu. Ngôn ngữ giao diện, ảnh đại diện và tên miền nằm trong tab **Cơ bản**:

- Dòng **Đang dùng**: đường gọi đang chạy (ChatGPT Live, Live bằng API key hoặc Đơn giản), kèm lý do và việc cần làm nếu Naota phải lùi xuống đường thấp hơn.
- **Giọng Naota**: danh sách giọng theo đường gọi. Chọn giọng là chọn luôn nhà cung cấp (Edge, OpenAI hay ElevenLabs). Có nút **▶ Nghe thử giọng**. Giọng OpenAI cần OpenAI API key ở trang **Models**.
- Mục **Cài sâu hơn** gồm **Cách gọi**, **Model trả lời nhanh** và **Mô hình** của nó (chỉ ở đường Cơ bản), **Đọc nhanh hay chậm** (chỉ ở đường Cơ bản), API key và Voice ID ElevenLabs (chỉ khi chọn giọng ElevenLabs). Ngôn ngữ nghe tự theo ngôn ngữ giao diện.
- **HÌNH ĐẠI DIỆN**: có hai nút, **Chọn ảnh** và **Về ảnh mặc định**.
- **ĐỊA CHỈ WEB & SSL**: gõ tên miền, bấm **Lưu rồi kiểm**, đọc hai nhãn `DNS:` và `SSL:`, sau đó bấm **Mở SSL** hoặc **Kiểm lại**.

Đọc kỹ hơn ở [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md) và [Thương hiệu & tên miền](15-thuong-hieu-ten-mien.md).

### Tab Cơ bản, phần Tự mở khi bật Windows

Nhóm này **chỉ hiện ở bản chạy trên Windows**, bản Docker hay Linux ẩn hẳn. Thẻ **Tự bật Naota** cho biết trạng thái ("Đang bật" hoặc "Đang tắt") và chỉ có một nút: **Cho tự khởi động** hoặc **Ngưng tự khởi động**. Khi bật, Naota tự chạy nền lúc bạn đăng nhập Windows, mở `localhost:7777` là dùng được.

#### Thẻ ghi "Đã bật nhưng không chạy"

Mở máy lên mà `localhost:7777` báo **ERR_CONNECTION_REFUSED** thì mở lại trang này. Naota tự kiểm ba nguyên nhân và ghi thẳng nguyên nhân dưới thẻ, vì cả ba đều **không để lại lỗi ở đâu cả**:

- **Windows đang chặn mục khởi động này.** Trong Task Manager, thẻ **Startup**, bấm Disable thì nó không xoá gì, chỉ ghi một cờ để Windows bỏ qua. Nhiều phần mềm "dọn máy, tăng tốc khởi động" cũng tắt bằng đúng cờ đó mà không hỏi. Bấm **Bật lại cho chạy đúng** là Naota tự gỡ cờ.
- **Thư mục cài đặt đã đổi chỗ**, lệnh khởi động vẫn trỏ tới đường dẫn cũ. Bấm bật lại để cập nhật.
- **Thiếu `start-naota.vbs` hoặc `.venv\Scripts\python.exe`.** Chạy lại `setup.bat` để dựng lại phần còn thiếu.

Thẻ ghi **Đang bật** mà không có cảnh báo nào, nhưng mở máy vẫn không lên, thì mở `server\naota.log` trong thư mục cài đặt. Đó là nơi máy chủ ghi lỗi khi nó có chạy nhưng chết giữa chừng.

Phần Second Brain (bộ nhớ, Wiki, cấu trúc vault) có trang riêng: [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md).

## Cập nhật lên bản mới

Phần này ở trang **Có gì mới**: bấm nút **Có gì mới** cạnh số phiên bản ở chân thanh bên (có bản mới thì nút đổi thành **Có bản mới**). Khung NAOTA trên cùng hiện phiên bản đang chạy, và cho biết GitHub có bản mới hay không.

- Có bản mới: "🆕 Đã có bản mới **v...** (máy đang chạy v...)", kèm nhãn môi trường (`Windows`, `Linux`, `macOS` hoặc `Docker / VPS`) và khối "Bản này có gì mới" liệt kê tối đa 2 bản gần nhất.
- Đã là bản mới nhất: "✅ Bạn đang chạy bản mới nhất (v...)".
- Lúc nào muốn so lại với bản mới nhất thì bấm **Kiểm lại**.

### Khi nào có nút "⬆ Cập nhật luôn"

Nút **⬆ Cập nhật luôn** chỉ hiện khi Naota tự cập nhật tại chỗ được. Naota không đoán theo tên nhà cung cấp, mà **dò thật** xem có container Watchtower đang lắng nghe hay không.

- Windows: có cập nhật một chạm.
- Linux hoặc macOS chạy thẳng trên máy: có.
- Docker, khi Watchtower đang chạy: có.
- Docker dựng từ compose cũ (chưa có Watchtower): không. Khung cập nhật nói rõ vì sao và cách lấy bản mới.

**Watchtower có sẵn** trong cả `docker-compose.yml` lẫn `docker-compose.hostinger.yml`. Cài mới là có nút ngay, không phải nhớ thêm lệnh nào.

**Vì sao máy này có nút mà máy kia không.** Trước đây Watchtower nằm trong `profiles: ["update"]`, nên lệnh quen tay `docker compose up -d` **không bật nó**, còn stack Hostinger thì không có nó. Máy nào vẫn thiếu nút là đang chạy bằng file compose cũ đó. Hãy lấy bản mới rồi dựng lại, đứng ở thư mục chứa file compose:

```bash
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
docker compose up -d --pull always
```

Hostinger thì vào Docker Manager bấm **Redeploy** (stack đọc lại compose từ URL). Chưa muốn đổi file compose thì có thể bật riêng Watchtower: `docker compose --profile update up -d`.

Tải lại trang là nút hiện ra. Không muốn dùng Watchtower thì vẫn cập nhật tay được: `docker compose up -d --pull always`.

**Muốn Naota TỰ cập nhật, khỏi bấm nút**: thêm `NAOTA_AUTO_UPDATE=true` vào `.env` (Hostinger: ô Environment) rồi dựng lại. Mặc định tắt là có chủ ý, vì tự cập nhật nghĩa là app tự khởi động lại bất cứ lúc nào có bản mới, cắt ngang việc nền đang chạy. Chu kỳ mặc định 24 giờ, đổi bằng `NAOTA_AUTO_UPDATE_INTERVAL` (tính bằng giây).

Trang Có gì mới tự phân biệt các trường hợp trên và ghi đúng cách xử lý cho máy bạn.

### 6 bước trên thanh tiến trình

Bấm **⬆ Cập nhật luôn**, Naota hỏi xác nhận ("Đưa Naota lên bản mới nhất ngay? App sẽ tắt rồi bật lại. Có lỗi thì hệ thống thử quay về bản cũ."). Đồng ý xong, một thanh tiến trình hiện ra và sáng dần qua 6 bước:

**Sửa soạn → Lấy code mới → Cài các thư viện → Mở lại → Xem máy chạy ổn chưa → Hoàn tất**

Bước đang chạy có dấu ⏳, bước đã qua có ✅. Trong lúc chạy, dòng trạng thái ghi "⏳ Đang cập nhật… bạn đừng đóng trang." Mã nguồn trên máy có sửa đổi riêng thì Naota báo "📦 Mấy chỗ bạn chỉnh tay ở máy này giờ nằm gọn trong git stash." (cất đi chứ không xoá). Xong thì hiện "✅ Cập nhật xong rồi. Đang tải lại trang…", và app tự tải lại sau khoảng 1,5 giây.

### Khi bản mới bị hỏng: lùi bản

Naota có sẵn đường lùi, không để bạn kẹt ở bản lỗi:

- **Tự lùi:** bản mới không qua được bước Xem máy chạy ổn chưa thì Naota tự quay về bản cũ. Thanh tiến trình hiện "↩ Bản vừa lên bị lỗi, Naota đang tự quay về bản trước…", xong thì báo "↩ Bản mới bị lỗi nên Naota đã **lùi về bản trước**."
- **Lùi tay trên Docker:** sau một lúc mà phiên bản vẫn chưa đổi, Naota báo "⚠ Bản mới chưa lên sau một lúc - có thể lỗi." rồi hiện khối **Muốn lùi bản trên Docker** với lệnh `docker compose pull && docker compose up -d`, kèm gợi ý ghim image `ghcr.io/vuongtex/naota:<phiên-bản-cũ>` rồi Redeploy.
- **Lỗi khác:** khung báo lỗi cụ thể và nhắc xem file `update.log`. Máy chủ không lên lại sau khoảng 3 phút thì khung ghi "Server chưa lên lại sau khoảng 3 phút - thử tải lại trang."

Dưới khung cập nhật là nhật ký phiên bản: từng bản có gì mới, chia trang, bản đang cài được đánh dấu.

## Máy chủ công khai: tạo admin sớm, bật 2FA

Naota chạy công khai (nghe trên `0.0.0.0`, tức VPS, Docker, Hostinger) mà chưa có tài khoản admin thì màn chạy lần đầu chỉ hỏi tên đăng nhập và mật khẩu. Nghĩa là **ai mở link trước khi có admin thì tạo được admin**, mà bộ não lại chạy toàn quyền trên máy. Vì vậy:

- **Nên làm:** khi deploy, đặt sẵn hai biến môi trường `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` (`install.sh` đã hỏi sẵn hai giá trị này). Naota tự tạo tài khoản admin lúc khởi động, mở app ra là màn đăng nhập luôn, không để hở lúc nào. Chi tiết biến môi trường xem [Cấu hình .env](16-cau-hinh-env.md).
- **Không đặt env:** mở app và tạo tài khoản ngay sau khi deploy, đừng để máy chủ công khai không có admin.
- **Đăng nhập lần đầu xong:** bật xác thực 2 lớp (2FA) ở trang **Tài khoản của bạn**. Xem [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).

## Tra nhanh nút và trạng thái

- **Bắt đầu dùng Naota →** (wizard): lưu workspace, tài khoản, nhà cung cấp rồi vào app.
- **Nối Claude** (Models, thẻ Claude Code): Naota chạy `claude setup-token` và hiện link claude.ai để lấy token dài hạn.
- **Gửi mã** (Models, sau khi bấm Nối Claude): gửi mã lấy từ trang claude.ai.
- **Dán mã token** (Models, thẻ Claude Code): dán token làm ở nơi khác bằng `claude setup-token`.
- **Làm token mới** (Models, thẻ Claude Code khi đã nối): đăng nhập claude.ai thêm một lần để có token dùng thêm 1 năm.
- **↻ Kiểm lại** (Models, thẻ Claude Code): nạp lại trạng thái khi chưa nối.
- **Gỡ** (Models): đăng xuất nhà cung cấp khỏi Naota.
- **Thay model ▾** (Models, phần Main Model và Model chạy ngầm): mở bảng chọn model.
- **Về mặc định** (Models, phần Model chạy ngầm): trả việc nền về model mặc định của Claude Code.
- "○ Chưa vào tài khoản" / "● Kết nối xong" (Models): trạng thái nhà cung cấp.
- **Hiện sơ đồ** / **Ẩn sơ đồ** (Tuỳ chỉnh, thẻ Sơ đồ bộ não): bật hoặc tắt đồ thị tri thức.
- **Chuẩn hóa bộ não đang chọn** (Tuỳ chỉnh, thẻ Chuẩn hóa bộ não): gom thư mục brain về cấu trúc phẳng.
- **Cho tự khởi động** / **Ngưng tự khởi động** (Tuỳ chỉnh, nhóm Tự mở khi bật Windows): cho Naota chạy nền khi đăng nhập Windows.
- **Kiểm lại** (trang Có gì mới): so phiên bản với GitHub.
- **⬆ Cập nhật luôn** (trang Có gì mới, chỉ hiện khi tự cập nhật được): chạy cập nhật 6 bước rồi tự tải lại trang.

## Mấy mẹo nhỏ

- Chỉ chạy trên máy cá nhân và không lo người lạ thì cứ để trống mật khẩu ở wizard cho vào nhanh. Sau này đặt mật khẩu ở trang **Tài khoản của bạn** cũng được.
- Vào app rồi mà thấy báo chưa đăng nhập Claude thì quay lại **Models**, bấm **Nối Claude** một lần là xong.
- Đổi ảnh đại diện và tên miền ở **Tuỳ chỉnh → Cơ bản**; giọng nói và tốc độ ở **Tuỳ chỉnh → Tiếng nói**.
- Cập nhật phiên bản xong mà giao diện không đổi thì bấm Ctrl+Shift+R để tải lại trang sạch.
- Chọn một model rẻ ở **Model chạy ngầm** ngay từ đầu: loop, việc Kanban, nhắc hẹn, tự học và tiêu hoá nguồn chạy khá nhiều, dùng chung model đắt là tốn hạn mức rất nhanh. Theo dõi con số thật ở trang [Mức dùng](23-muc-dung-token.md).

## Khi gặp trục trặc

- **Báo "Mật khẩu cần ít nhất 8 ký tự.":** mật khẩu phải có từ 8 ký tự trở lên.
- **Báo "Tài khoản đã có sẵn - bạn đăng nhập nhé.":** admin đã được tạo từ trước (ví dụ qua env). Dùng màn đăng nhập với tài khoản và mật khẩu đã đặt.
- **Claude báo chưa đăng nhập:** vào **Models**, ở thẻ Claude Code bấm **Nối Claude**, mở link, dán mã nếu trang hiện mã rồi bấm **Gửi mã**. Máy vẫn chạy kiểu đăng nhập cũ thì bấm **Đổi sang token dùng lâu**. Đường lui: chạy `claude auth login --claudeai` trong terminal của máy chủ.
- **Claude báo token sắp hết hạn hoặc đã hết hạn:** vào **Models**, thẻ Claude Code, bấm **Làm token mới** rồi đăng nhập claude.ai thêm một lần.
- **Quên mật khẩu admin:** ở màn đăng nhập bấm "Không nhớ mật khẩu?" để xem hướng dẫn. Trên Windows, bấm đúp `reset-auth.bat` trong thư mục cài Naota (Mac: `reset-auth.command`): mật khẩu cũ bị xoá, mở lại Naota rồi vào Tài khoản của bạn đặt mật khẩu mới. Trên máy chủ thì đổi `NAOTA_ADMIN_PASSWORD` rồi khởi động lại. Xem thêm [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).
- **Sai quá nhiều lần khi đăng nhập, bị báo "Quá nhiều lần sai":** Naota khoá tạm để chống dò mật khẩu. Đợi ít phút rồi thử lại.
- **Bấm cập nhật mà báo "Đang cập nhật rồi, chờ chút.":** đang có một lần cập nhật khác chạy. Đợi nó xong rồi thử lại.
- **Docker hay VPS báo "image Docker còn đang đóng gói":** bản mới vừa phát hành, image Docker thường xong sau 2 đến 5 phút. Thử lại sau ít phút. Watchtower chạy xong mà không thay được bản mới thì trang báo lý do, và bấm lại được ngay.
- **Không thấy nút "⬆ Cập nhật luôn":** bạn đang chạy Docker mà Watchtower chưa chạy. Trang Có gì mới nói rõ máy bạn thiếu gì. Trên VPS tự quản, chạy `docker compose --profile update up -d` một lần rồi tải lại trang; lệnh `docker compose up -d` thường lệ KHÔNG bật Watchtower vì nó nằm trong profile riêng. Trên Hostinger thì không bật được, hãy dùng Redeploy.
- **Mở đúng cổng mà không thấy app:** xem địa chỉ có đúng `http://localhost:7777` (hoặc IP VPS kèm cổng 7777) không. Vừa sửa code thì khởi động lại máy chủ rồi thử lại.

Còn vướng thì xem thêm [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

## Đọc thêm

- [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md): việc nên làm đầu tiên sau khi thiết lập xong.
- [Models & engine](10-models-va-engine.md): chi tiết từng nhà cung cấp và cách đổi model.
- [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md): nối nguồn dữ liệu ở trang **Kết nối dữ liệu**.
- [Plugins](20-plugins.md): thêm công cụ gốc cho mọi engine.
- [Việc / Kanban](21-viec-kanban.md): giao một việc chạy nền.
- [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md): việc lặp theo chu kỳ và nhắc theo giờ.
- [Tự học](22-tu-hoc.md): gộp bộ nhớ và soát sức khoẻ Wiki.
- [Mức dùng: token & chi phí](23-muc-dung-token.md): xem token đã tiêu theo ngày và theo nhà cung cấp.
- [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md): siết quyền truy cập trước khi đưa lên VPS.
