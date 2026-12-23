# 📚 Tài liệu NAOTA

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/README.md)*

Đây là bộ hướng dẫn dùng NAOTA, mỗi chức năng một trang. Trang nào cũng đọc riêng được: mở ở đâu, bấm nút nào, dùng ra sao.

> Lần đầu dùng? Đọc phần [Cài đặt trong README](i18n/vi/README.md#-cài-đặt) trước, sau đó sang trang [01 - Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md).

Thanh điều hướng của dashboard để bốn trang hay dùng nhất ở trên cùng (Bản đồ bộ não, Trò chuyện, Việc cần làm, Văn phòng), rồi tới **5 nhóm**: Đội ngũ · Kiến thức · Kết nối · Hệ thống · Nâng cao. Mục lục bên dưới cũng chia theo cách đó.

## Mục lục

### Bước đầu tiên

- [01 - Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md): tạo tài khoản quản trị, đăng nhập bộ não, chọn engine và model, trang Cài đặt.

### Việc dùng mỗi ngày (đầu thanh bên và nhóm Kiến thức)

- [02 - Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md): chat, nói không cần tay, lệnh bắt đầu bằng dấu gạch chéo, nút trả lời nhanh, gửi file, tạo ảnh.
- [03 - Đồ thị tri thức](03-do-thi-tri-thuc.md): wikilink, màu theo danh mục, xem đồ thị lớn dần theo thời gian, các công tắc của đồ thị.
- [04 - Phiên hội thoại](04-phien-hoi-thoai.md): lưu, mở lại, đổi tên, xoá, tìm trong mọi cuộc chat, nén cuộc chat dài.
- [05 - Quản lý tệp tin](05-quan-ly-tep-tin.md): xem file trong brain, tìm theo tên hay nội dung, sửa thẳng file .md và .txt, tải lên và tải về.

### Dòng lệnh (nhóm Nâng cao)

- [27 - Terminal](27-tab-code-terminal.md): dòng lệnh thật của máy đang chạy Naota, mở ngay trên dashboard, không cần SSH.

### Thêm năng lực (nhóm Đội ngũ)

- [06 - Skills](06-skills.md): chia nhóm, tìm, bật tắt, thêm, sửa, xoá, nhập và xuất skill.
- [07 - Agents & Workflows](07-agents-va-workflows.md): tạo trợ lý chuyên một việc và nối thành chuỗi nhiều bước tự chạy.
- [20 - Plugins](20-plugins.md): thêm tool hay hook dùng chung cho mọi engine, chỉ cần một thư mục Python.
- [25 - Chatbot (Bot chuyên trách)](25-chatbot.md): cho Agent ra tiếp khách qua bot Telegram hay Zalo riêng, có brain riêng, bí thì chuyển cho nhân viên.
- [28 - Hội thoại khách (Hộp thư)](28-hoi-thoai-khach.md): đọc ở một chỗ mọi cuộc chat khách nhắn cho bot và cho Zalo cá nhân, cần người thật thì vào tiếp.
- [29 - Slack và WhatsApp](29-slack-whatsapp.md): chat với Naota và đặt bot tiếp khách trên Slack (không cần tên miền) và WhatsApp (API chính thức của Meta).
- [30 - Discord và Lark/Feishu](30-discord-lark.md): chat với Naota từ Discord và Lark/Feishu, cài ở trang Kênh của tôi, không cần tên miền.
- [31 - Messenger](31-messenger.md): đặt bot tiếp khách trả lời hộp thư Fanpage Facebook (API chính thức của Meta, cần tên miền HTTPS).
  - [Nối Messenger từng bước](31-messenger-tung-buoc.md): chỉ từng cú bấm trên trang Meta, cho người làm lần đầu.
- [36 - WeChat](36-wechat.md): đặt bot tiếp khách trả lời người theo dõi WeChat Official Account (API chính thức, cần tên miền và tài khoản đã xác minh).
- [32 - Theo dõi trang web](32-theo-doi-trang.md): canh giá, canh một cụm chữ hay mọi thay đổi trên một trang, chạy theo lịch, không tốn token.
- [33 - Phiên đăng nhập (cookie)](33-kho-dang-nhap.md): cất phiên đăng nhập (cookie) riêng để Naota đọc và canh được những trang phải đăng nhập.
- [38 - Trình duyệt](38-trinh-duyet.md): lướt web bằng Chromium thật trên máy chạy Naota, ngay trong dashboard. Đăng nhập rồi lưu phiên vào Phiên đăng nhập, file tải về nằm trong brain.

### Việc chạy nền (trang Việc cần làm và Ghi nhớ)

- [08 - Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md): nhiều vòng lặp chạy nền, nhắc hẹn theo giờ hoặc theo cron.
- [21 - Việc (Kanban)](21-viec-kanban.md): giao mục tiêu bằng lời, AI tự viết rõ việc rồi chạy ngầm.
- [22 - Tự học](22-tu-hoc.md): sau mỗi cuộc chat, Naota tự rút ký ức, viết Wiki và kỹ năng, hoàn tác được.

### Kết nối và kênh (nhóm Kết nối)

- [09 - Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md): kho dịch vụ ngoài, nhiều tài khoản, phân quyền, báo cáo bằng số thật.
- [11 - Kênh Telegram](11-telegram.md): hỏi Naota bằng điện thoại, gửi và nhận file.
- [26 - Kênh Zalo Bot](26-kenh-zalo-bot.md): hỏi Naota trên Zalo bằng API chính thức, ghép nối chỉ một cú bấm.
- [12 - Zalo Agent MCP](12-zalo.md): đăng nhập bằng QR, đọc và tìm lịch sử, gửi tin qua MCP chuẩn.
- [24 - Naota CLI (terminal)](24-cli-terminal.md): gõ `naota "..."` trong terminal, token API, dùng trong script.

### Bộ não và dữ liệu

- [13 - Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md): nhiều brain, bộ nhớ sống, tiêu hoá tri thức.
- [34 - GitHub ngay trong khung chat](34-github-trong-chat.md): gắn repo vào cuộc chat. Naota tự kiểm, đẩy lên, mở PR, theo dõi CI, đỏ thì sửa, xanh thì merge.
- [35 - Zalo OA](35-zalo-oa.md): đặt bot tiếp khách trả lời hộp thư Zalo Official Account (API chính thức OA v3, cần tên miền HTTPS).
- [18 - Sao lưu brain lên GitHub](18-sao-luu-github.md): đồng bộ hai chiều với repo riêng, khôi phục khi mất máy hay mất VPS.
- [19 - Task & Dataview trong note](19-task-va-dataview.md): tick ô việc là tự lưu như Obsidian, khối ```dataview chạy thật.

### Tài khoản, thương hiệu, cấu hình (nhóm Hệ thống)

- [10 - Models & engine](10-models-va-engine.md): đổi bộ não giữa Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Gemini, Anthropic, Groq, Ollama mà không mất chức năng nào; mức suy nghĩ; model việc nền.
- [14 - Bảo mật & tài khoản](14-bao-mat-tai-khoan.md): bắt buộc đăng nhập, mật khẩu, giới hạn số lần thử, mã hoá khoá bí mật.
- [15 - Thương hiệu & tên miền riêng](15-thuong-hieu-ten-mien.md): đổi logo và ảnh đại diện, trỏ tên miền, bật HTTPS.
- [16 - Cấu hình .env](16-cau-hinh-env.md): tra cứu mọi biến môi trường.
- [23 - Mức dùng: token & chi phí](23-muc-dung-token.md): Naota tự đếm token vào và ra theo ngày, theo nhà cung cấp, theo nguồn tiêu.

### Khi gặp trục trặc

- [17 - Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md): các lỗi hay gặp và cách sửa.

---

## Bản tiếng Anh

**Mọi trang đều đã có bản tiếng Anh.** Ngay dưới tiêu đề của mỗi trang có dòng đổi ngôn ngữ, bấm vào là sang đúng trang kia. Mục lục tiếng Anh nằm ở [docs/en/](en/README.md). Ở gốc repo còn có [README.md](../README.md), [QUICKSTART.en.md](../QUICKSTART.en.md), [DEPLOY.en.md](../DEPLOY.en.md) và [CONTRIBUTING.md](../CONTRIBUTING.md) (bản tiếng Việt: [i18n/vi/CONTRIBUTING.md](i18n/vi/CONTRIBUTING.md)).

Bản tiếng Việt là bản gốc. Muốn sửa nội dung thì sửa bên tiếng Việt trước, rồi cập nhật trang tiếng Anh tương ứng, để hai bên không nói khác nhau. Riêng README: `README.md` ở gốc repo là trang đầu ngắn bằng tiếng Việt, bản tiếng Việt đầy đủ nằm ở [i18n/vi/README.md](i18n/vi/README.md), còn bản tiếng Anh đầy đủ là `README.en.md`.

---

> Cách viết tài liệu: tiếng Việt, sát thực tế, ngắn gọn. Không dùng ký tự em dash (U+2014), thay bằng dấu gạch nối "-". Quy ước hệ thống cho AI agent nằm ở [CLAUDE.md](../CLAUDE.md).
