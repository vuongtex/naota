# 35 - Zalo OA (Official Account)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/35-zalo-oa.md)*

Bot chuyên trách có thể trả lời hộp thư **Zalo Official Account**, tức trang doanh nghiệp mà khách bấm Quan tâm. Nó chạy như bot trên Zalo Bot, Messenger hay Telegram: cùng Agent, cùng brain, cùng giờ trực, mọi cuộc chat vào Hộp thư, và bạn tiếp quản được khi cần người thật.

Kênh này khác hai kênh Zalo đã có:

- **Zalo Bot** (tài liệu 26): bot tạo trong "Zalo Bot Manager", tên phải bắt đầu bằng chữ Bot. Không cần tên miền.
- **Zalo cá nhân** (tài liệu 12): chính nick Zalo của bạn, đăng nhập bằng QR.
- **Zalo OA** (trang này): trang Official Account của doanh nghiệp, đi qua API chính thức OA Open API v3.

Những điều cần biết về Zalo OA:

- **Cách nối**: webhook, tức Zalo gọi vào Naota, nên **cần tên miền HTTPS**.
- **Nhóm**: không có, chỉ chat riêng với OA.
- **File**: nhận được ảnh, file, tin thoại. Gửi được ảnh JPG/PNG/GIF (tối đa 1MB) và PDF, DOC, DOCX (tối đa 5MB).
- **Tin thoại**: chép thành chữ, cần một bộ nghe (gói ChatGPT, key Groq/OpenAI/Gemini, hoặc bộ nghe offline).
- **Trả lời**: bằng "tin tư vấn", chỉ trong khoảng thời gian Zalo cho phép sau tin cuối của khách.
- **Định dạng**: chữ thường. Zalo không hiện Markdown, nên Naota tự bỏ ký hiệu.

## Bước 1: Tạo app trên Zalo for Developers (làm một lần)

1. Vào [developers.zalo.me](https://developers.zalo.me), đăng nhập bằng tài khoản quản trị OA, bấm **Tạo ứng dụng**.
2. Trong app, mở mục **Official Account** và liên kết OA của bạn với app.
3. Ở trang Thông tin ứng dụng, chép **App ID** và **Khóa bí mật của ứng dụng** (App secret key).

## Bước 2: Xác thực tên miền và đặt webhook

Zalo chỉ gửi tin tới một địa chỉ HTTPS trên tên miền đã xác thực, và máy chủ Zalo phải gọi được địa chỉ đó từ Internet. Địa chỉ `.ts.net` của chế độ Tailscale trong Naota chỉ máy trong tailnet của bạn mở được, nên Zalo không gọi tới (form của Naota có cảnh báo). Hãy dùng tên miền riêng (Cài đặt, Tên miền) hoặc Cloudflare Tunnel.

1. Mở Naota **bằng tên miền HTTPS**, vào **Chatbot**, tab **Các bot**, bấm **Nối thêm kênh**, chọn **Zalo OA**. Form hiện **Địa chỉ nhận webhook** và ô **Mã Zalo dùng để xác minh tên miền**.
2. Bên Zalo, ở mục **Xác thực tên miền**, nhập tên miền của Naota và chọn cách xác thực bằng **file HTML**. Zalo đưa một tên file dạng `zalo_verifier<mã>.html`.
3. Dán tên file đó (hoặc thẻ meta Zalo đưa) vào ô bên Naota, bấm **Lưu mã này**. Naota bắt đầu phục vụ đúng file đó. Quay lại Zalo, bấm **Xác thực**.
4. Vào mục **Webhook** của app, dán **Địa chỉ nhận webhook** Naota đang hiện (dạng `https://<tên miền>/zalo-oa/webhook`). Bật các sự kiện **user_send_text**, **user_send_image**, **user_send_file**, **user_send_audio**, **user_send_sticker**, **user_send_location**. Bật thêm **oa_send_text**, **oa_send_image**, **oa_send_file** để bot thấy tin và file nhân viên gửi cho khách từ app OA (xem phần cuối).
5. Bấm **Kiểm tra** rồi **Cập nhật**. Lúc này Naota chưa có OA secret key nên chưa kiểm được chữ ký. Dù vậy nó vẫn trả 200 cho lượt thử của Zalo (tin chưa ký thì bỏ, không tới bot nào), nên Zalo lưu được webhook.
6. Lưu xong, mục Webhook hiện **OA secret key** (khóa bí mật của OA). Chép lại để dùng ở Bước 4. Naota dùng khoá này kiểm chữ ký từng tin, tin sai chữ ký bị bỏ.

## Bước 3: Khai Callback URL cho OAuth v4 (làm một lần)

Zalo đã chuyển việc cấp quyền OA sang **OAuth v4** (mã cấp quyền kèm PKCE). Naota làm đúng cách này, nên bạn không phải tự lấy refresh token nữa.

1. Ở form **Nối thêm kênh**, **Zalo OA**, Naota hiện **Callback URL** dạng `https://<tên miền>/zalo-oa/oauth/callback`.
2. Trên developers.zalo.me, trong app, mục **Official Account**, dán địa chỉ đó vào ô **Callback URL** rồi lưu. Tên miền phải là tên miền đã xác thực ở Bước 2.

## Bước 4: Thêm tài khoản Zalo OA trong Naota

### Cách nhanh: Cấp quyền bằng Zalo (OAuth v4)

1. Ở ô Token của form **Nối thêm kênh**, **Zalo OA**, dán `<App ID> <App secret key> <OA secret key>`, ngăn nhau bằng dấu cách. Muốn chắc không lẫn thứ tự hai khoá ngắn thì ghi kèm tên: `app_secret=...` và `oa_secret=...`.
2. Bấm **Cho phép qua Zalo**. Một tab Zalo mở ra: chọn đúng OA, bấm **Cho phép**. Tab tự đóng.
3. Naota đổi mã cấp quyền lấy cặp access token và refresh token, đọc tên OA rồi tự lưu kênh. Không cần bấm Kiểm tra hay Lưu.
4. Vào **Chatbot**, **Các bot** để tạo bot mới hoặc gắn bot có sẵn vào kênh này. Bật bot là bắt đầu trả lời khách nhắn OA.

Access token chỉ sống khoảng 25 giờ. Refresh token sống khoảng 3 tháng, và mỗi cái chỉ dùng được **một lần**. Naota tự làm mới và lưu ngay cặp mới vào kho tài khoản đã mã hoá, nên bot chạy đều thì không bao giờ phải cấp quyền lại.

**Cấp quyền lại:** khi refresh token chết (Naota tắt quá 3 tháng, hoặc bạn thu hồi quyền của app), mở **Chỉnh** kênh Zalo OA và bấm **Cho phép lại qua Zalo**. Naota dùng các khoá đã lưu, nên để trống ô Token cũng được. Bot đang trực tự chạy lại với cặp token mới.

### Cách cũ: dán refresh token lấy từ API Explorer

Vẫn dùng được nếu bạn chưa khai Callback URL.

1. Mở **API Explorer** trên developers.zalo.me (mục Công cụ), chọn loại **OA Access Token**, đúng app và OA, bấm lấy token, cho phép app truy cập OA, rồi chép **Refresh token**.
2. Ở ô Token, dán bốn thứ: `<App ID> <App secret key> <OA secret key> <Refresh token>`.
3. Bấm **Thử xem**, rồi bấm **Lưu lại** ngay sau đó. Lúc kiểm tra, refresh token vừa dán đã bị dùng. Cặp mới nằm chờ trong Naota khoảng 30 phút và được ghi vào tài khoản khi bạn lưu.

## Khi bot không trả lời

- **Bot báo thiếu OA secret key:** Naota không cho bot chạy khi thiếu khoá này, vì mọi tin sẽ bị từ chối chữ ký mà không ai hay. Sửa kênh, dán lại đủ khoá.
- **Trang Zalo báo sai redirect_uri hay callback:** Callback URL trên app Zalo phải đúng y địa chỉ Naota hiện ở form (Bước 3), và bạn phải mở Naota bằng chính tên miền đó.
- **"Zalo không làm mới được token":** refresh token sai, đã dùng rồi, hoặc đã quá 3 tháng. Mở Sửa kênh, bấm **Cho phép lại qua Zalo**.
- **Lỗi -230, hoặc báo khách lâu không nhắn:** Zalo chỉ cho OA trả lời trong một khoảng thời gian sau tin cuối của khách. Khách nhắn lại là mở lại.
- **Lỗi -224:** gói dịch vụ của OA chưa cho dùng tính năng này qua API. Xem gói ở [oa.zalo.me](https://oa.zalo.me).
- **Bot không biết báo giá nhân viên vừa gửi:** bật các sự kiện oa_send_text, oa_send_image, oa_send_file ở mục Webhook của app. Từ đó tin nhân viên gửi từ app OA hiện trong Hộp thư (nhãn Nhân viên), và bot đọc được nội dung file. PDF, Word, Excel thì đọc thẳng. Ảnh thì nhờ một bộ não đã nối có khả năng xem ảnh (model chính, gói ChatGPT hoặc Claude Code) đọc giúp. Bot chỉ ghi nhận, không tự trả lời tin của nhân viên.
- **Bấm Kiểm tra webhook, Zalo báo lỗi 408:** máy chủ Zalo không gọi tới Naota kịp. Hay gặp nhất là địa chỉ `.ts.net` (Tailscale chỉ mở trong tailnet). Thử từ chính máy chủ thì vẫn chạy vì máy chủ nằm trong tailnet, nên đừng tin lượt thử đó. Hãy dùng điện thoại, tắt Wi-Fi, tắt Tailscale, mở `https://<địa chỉ>/zalo-oa/webhook`. Không mở được thì Zalo cũng không tới được.
- **Không có tin nào tới:** xem webhook có đúng địa chỉ HTTPS của Naota và đã bật các sự kiện user_send_* chưa. Naota không trả lời nhiều lần liền thì Zalo bỏ webhook, khi đó bật lại ở trang app.

Naota không đọc lại được tin cũ của OA từ trước lúc nối. Hộp thư bắt đầu từ tin đầu tiên tới qua webhook.
