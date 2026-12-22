# 29 - Slack và WhatsApp

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/29-slack-whatsapp.md)*

Naota trò chuyện được trên Slack và WhatsApp. Cũng như Telegram và Zalo, có hai cách dùng:

- **Kênh điều khiển.** Bạn nhắn với chính Naota, dùng brain, công cụ và việc nền của bạn. Cài ở trang **Kênh của tôi**.
- **Bot khách hàng.** Một agent riêng lo trả lời khách hoặc người trong đội. Mọi cuộc chat đổ về một hộp thư chung, và khi cần thì người thật vào tiếp quản. Cài ở trang **Chatbot**.

Hai kênh khác nhau ở mấy điểm sau:

| | Slack | WhatsApp |
|---|---|---|
| Cách nối với Naota | Socket Mode: Naota tự mở đường nối ra ngoài, **không cần tên miền** | Webhook: Meta gọi vào Naota, nên **phải có tên miền HTTPS** |
| Chat nhóm | Có, trong kênh. Naota trả lời trong thread khi được gọi tên | Không, chỉ chat riêng |
| Gửi nhận file | Ảnh và tài liệu, cả gửi lẫn nhận | Ảnh và tài liệu, cả gửi lẫn nhận |
| Tin nhắn thoại | Đổi ra chữ. Cần một bộ nghe: gói ChatGPT, key Groq, OpenAI hoặc Gemini, hay bộ nghe offline | Đổi ra chữ, cần bộ nghe như bên Slack |
| Naota nhắn trước | Lúc nào cũng được | Chỉ trong 24 giờ tính từ tin cuối của người đó |

---

## Slack

### Bước 1. Tạo app Slack

Làm một lần, mất chừng 3 phút.

1. Vào [api.slack.com/apps](https://api.slack.com/apps). Bấm **Create New App**, chọn **From an app manifest**, rồi chọn workspace.
2. Ở ô manifest, chọn tab **JSON**, dán nội dung dưới đây, rồi bấm **Create**:

```json
{
  "display_information": {"name": "Naota"},
  "features": {
    "bot_user": {"display_name": "Naota", "always_online": true},
    "app_home": {"messages_tab_enabled": true, "messages_tab_read_only_enabled": false}
  },
  "oauth_config": {"scopes": {"bot": [
    "app_mentions:read", "chat:write", "im:history", "im:read", "im:write",
    "channels:history", "channels:read", "groups:history", "groups:read",
    "mpim:history", "mpim:read", "files:read", "files:write", "users:read"
  ]}},
  "settings": {
    "event_subscriptions": {"bot_events": [
      "app_mention", "message.im", "message.channels", "message.groups", "message.mpim",
      "member_joined_channel", "channel_left", "group_left"
    ]},
    "socket_mode_enabled": true,
    "org_deploy_enabled": false,
    "token_rotation_enabled": false
  }
}
```

**App của bạn tạo theo hướng dẫn cũ?** Nó vẫn chạy tốt. Nếu muốn có thêm tên kênh trong hộp thư, thông báo khi bot được thêm vào hay bị gỡ khỏi kênh, và chat nhóm nhiều người (group DM), thì mở mục **App Manifest** của app, dán lại manifest ở trên, lưu, rồi bấm **Install App → Reinstall to Workspace**. Token không đổi.

3. Vào **Basic Information → App-Level Tokens → Generate Token and Scopes**. Thêm scope `connections:write`, tạo token, rồi chép token có đầu là `xapp-`.
4. Vào **Install App → Install to Workspace**. Chép **Bot User OAuth Token**, là token có đầu `xoxb-`.

### Bước 2a. Kênh điều khiển: bạn nhắn với Naota

1. Mở trang **Kênh của tôi**, chọn tab **Slack**. Dán bot token và app token, bấm **Lưu rồi bật kênh**.
2. Mở Slack, tìm app trong mục **Apps** và nhắn một câu bất kỳ. Tên bạn hiện trên thẻ, kèm một mã 4 số. So mã cho khớp rồi bấm **Đồng ý**. Danh sách ban đầu để trống là có chủ ý: không ai đụng được vào brain của bạn cho tới khi bạn cho phép.
3. Từ giờ, bạn nhắn riêng cho bot, hoặc gọi `@Naota` trong một kênh đã mời bot vào (`/invite @Naota`). Bot trả lời trong thread.

Trên Slack, lệnh cho bot bắt đầu bằng `!` chứ không phải `/`, vì Slack đã dùng `/` cho lệnh của nó. Ví dụ: `!stop`, `!new`.

### Bước 2b. Bot khách hàng

1. Tạo một app Slack **khác** (làm lại Bước 1, đặt tên khác). Như vậy khách không bao giờ chạm được tới kênh điều khiển của bạn.
2. Mở trang **Chatbot** → **Các kênh**, thêm tài khoản kênh **Slack**. Dán cả hai token, **cách nhau một dấu cách**: `xoxb-... xapp-...`.
3. Tạo bot ngay trên trang đó rồi gắn tài khoản vừa thêm vào bot.

---

## WhatsApp

Naota chỉ dùng WhatsApp qua **WhatsApp Business Cloud API** chính thức của Meta. Naota không đăng nhập vào WhatsApp cá nhân, vì làm thế là trái điều khoản của WhatsApp và số rất dễ bị khoá.

### Cần có trước

- Naota phải mở được bằng **HTTPS qua tên miền**, ví dụ một VPS có tên miền (xem [DEPLOY.md](../DEPLOY.md)). Meta không chấp nhận `http://` hay địa chỉ IP.
- Nếu bạn chưa đặt mật khẩu đăng nhập, tên miền phải là tên Naota đã biết: tên miền riêng (xem [15 - Thương hiệu và tên miền](15-thuong-hieu-ten-mien.md)) hoặc tên ghi trong `NAOTA_ALLOWED_HOSTS`. Không thì Naota trả Meta mã 403.
- Meta có thể thu phí với một số cuộc hội thoại. Hãy xem bảng giá hiện hành của họ.

### Bước 1. Tạo app Meta

Làm một lần.

1. Vào [developers.facebook.com](https://developers.facebook.com) → **My Apps → Create App**, chọn loại **Business**, rồi thêm sản phẩm **WhatsApp**.
2. Vào **WhatsApp → API Setup** và ghi lại **Phone number ID**. Đây là một mã số, không phải số điện thoại. Số thử nghiệm miễn phí chỉ nhắn được cho tối đa 5 số bạn đã xác minh ở trang đó. Muốn chạy thật thì thêm số thật.
3. Lấy **access token dùng mãi**: vào Business Settings → **Users → System users**, thêm một người dùng hệ thống, gán app cho họ với toàn quyền, rồi bấm **Generate token** với hai quyền `whatsapp_business_messaging` và `whatsapp_business_management`. Đừng dùng token ở trang API Setup, vì nó hết hạn sau 24 giờ.
4. Vào **App settings → Basic**, bấm hiện rồi chép **App secret**. Naota dùng nó để kiểm mỗi lần webhook gọi vào có đúng là Meta gọi không.

### Bước 2a. Kênh điều khiển

1. Mở trang **Kênh của tôi**, chọn tab **WhatsApp**. Điền Phone number ID, Access token và App secret, rồi bấm **Lưu rồi bật kênh**.
2. Thẻ sẽ hiện **Callback URL** và **Verify token**. Sang trang Meta, vào **WhatsApp → Configuration → Webhook → Edit**, dán cả hai, bấm **Verify and save**, rồi đăng ký trường **messages**.
3. Dùng WhatsApp của bạn nhắn cho số doanh nghiệp. Tên bạn hiện trên thẻ, kèm mã. Bấm **Cho phép**.

### Bước 2b. Bot khách hàng

1. Dùng một số khác. Mỗi số chỉ thuộc về một bot.
2. Mở trang **Chatbot** → **Các kênh**, thêm tài khoản kênh **WhatsApp**. Dán ba giá trị, **cách nhau dấu cách**: `<phone number id> <access token> <app secret>`.
3. Webhook dùng chung Callback URL và Verify token của trang Kênh Admin. Một địa chỉ phục vụ được mọi số. Naota tự chia tin theo số mà khách nhắn tới.

### Luật 24 giờ của WhatsApp

Doanh nghiệp chỉ được nhắn tự do cho một người trong vòng **24 giờ** tính từ tin cuối người đó gửi. Quá 24 giờ thì chỉ gửi được tin mẫu (template) đã được duyệt. Với Naota, điều này có nghĩa là:

- Trả lời một tin nhắn thì không bao giờ bị chặn.
- Kết quả việc nền (loop, việc Kanban, nhắc hẹn) xong sau hơn 24 giờ kể từ lần cuối bạn nhắn thì không gửi qua WhatsApp được. Kết quả không mất: nó vẫn nằm trong hộp thư trên dashboard (biểu tượng quả chuông). Nhắn cho bot một câu bất kỳ là mở lại được 24 giờ.

---

## Gặp trục trặc

- **Thẻ Slack báo `invalid_auth`.** Bot token sai hoặc đã bị thu hồi. Cài lại app rồi chép token `xoxb-` mới.
- **Thẻ Slack báo app token bị từ chối.** Token `xapp-` thiếu scope `connections:write`, hoặc app chưa bật Socket Mode.
- **Slack không trả lời trong kênh.** Mời bot vào kênh (`/invite @Naota`) rồi gọi tên nó.
- **Meta báo không xác minh được callback.** Địa chỉ không dùng HTTPS, tên miền chưa được cho phép, hoặc bạn gõ sai verify token.
- **Tin WhatsApp không tới đâu cả.** Bạn chưa đăng ký trường **messages**, hoặc Phone number ID là của một số khác.
- **WhatsApp báo lỗi 190.** Access token đã hết hạn. Hãy dùng token của System User, không dùng token 24 giờ.
- **WhatsApp báo lỗi 131047.** Đã quá 24 giờ, xem mục "Luật 24 giờ" ở trên.
