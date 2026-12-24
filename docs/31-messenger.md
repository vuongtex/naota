# 31 - Messenger (Fanpage Facebook)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/31-messenger.md)*

Bot chuyên trách có thể trả lời hộp thư Fanpage Facebook, như bot đang trả lời trên Zalo hay Telegram: cùng Agent, cùng brain, cùng giờ trực, mọi cuộc chat vào tab Hội thoại, và bạn tiếp quản được khi cần người thật.

Những điều cần biết về Messenger:

- **Cách nối**: webhook, tức Meta gọi vào Naota, nên **cần tên miền HTTPS**.
- **Nhóm**: không có, chỉ chat riêng với Page.
- **File**: ảnh và tài liệu, gửi và nhận đều được.
- **Tin thoại**: chép thành chữ, cần một bộ nghe (gói ChatGPT, key Groq/OpenAI/Gemini, hoặc bộ nghe offline).
- **Trả lời**: chỉ trong 24 giờ kể từ tin cuối của khách.
- **Định dạng**: chữ thường. Messenger không hiện Markdown, nên Naota tự bỏ ký hiệu.
- **Bình luận Fanpage**: có. Mỗi bình luận gốc là một hội thoại trong tab Hội thoại.

## Cách nhanh nhất: nút Vào bằng Facebook

Không cần Graph API Explorer, không phải chép Page ID hay token. Làm lần đầu và muốn xem từng cú bấm trên trang Meta thì đọc [Nối Messenger từng bước](31-messenger-tung-buoc.md).

1. Trên [developers.facebook.com/apps](https://developers.facebook.com/apps), tạo một app có trường hợp sử dụng Messenger và thêm bốn quyền `pages_read_engagement`, `pages_read_user_content`, `pages_manage_engagement`, `pages_manage_posts`. Việc này làm một lần.
2. Mở Naota bằng tên miền HTTPS, vào **Kết nối dữ liệu**, thẻ **Nối với Meta**, bấm **Nối một Fanpage**. Form hiện sẵn hai địa chỉ, mỗi cái có nút **Chép**:
   - **Địa chỉ trả về**: dán vào ô **Valid OAuth Redirect URIs** trong phần cài đặt **Facebook Login** của app. App chưa có Facebook Login thì thêm sản phẩm đó trước.
   - **Link trang quyền riêng tư**: trang này do Naota tự phục vụ. Dán vào **Cài đặt ứng dụng, Thông tin cơ bản**, cả ô Chính sách quyền riêng tư lẫn ô Hướng dẫn xoá dữ liệu.
3. Dán **App ID** và **App secret**, chọn cách xử lý bình luận, rồi bấm **Vào bằng Facebook**. Một tab Facebook mở ra: đăng nhập, tick các Fanpage, đồng ý các quyền.
4. Quay về tab Naota. Danh sách Fanpage hiện ra: tick Trang muốn nối, bấm **Nối các Trang bạn đã tick**. Naota tự lấy token Trang không hết hạn, khai webhook, gắn Trang vào app, rồi hiện bảng kiểm tra cho từng Trang.
5. Vào **Chatbot**, tab **Bot**, tick kênh vừa nối vào một bot rồi bật bot. Chưa có bot thì Naota chưa nhận tin.
6. Chuyển app sang chế độ **Live** (xem phần "Thử, rồi mở cho mọi người"), rồi thử bằng một nick Facebook không có vai trò gì trong app.

## Đăng bài lên Fanpage

Cũng với lần nối ở thẻ Nối với Meta, Naota đăng được bài lên Trang: chữ, ảnh, album, video, và sửa, xoá bài. Nhắn Naota "đăng bài này lên Fanpage" để đăng ngay, hoặc "8 giờ sáng mỗi ngày đăng một bài" để đặt lịch.

Việc này cần quyền `pages_manage_posts`. Nút Vào bằng Facebook tự xin quyền đó, nhưng app phải được thêm quyền trước (xem [hướng dẫn từng bước](31-messenger-tung-buoc.md)). Trang đã nối từ trước bản 1.1.0 thì bấm Vào bằng Facebook lại một lần. Bảng kiểm tra có dòng **Đăng bài lên Trang** cho biết còn thiếu quyền hay không. Chợ ứng dụng đã gỡ thẻ Facebook Trang; máy nào đã cài thẻ đó thì vẫn dùng như cũ.

## Số liệu bài viết (không bắt buộc)

Muốn Naota đọc lượt tiếp cận, lượt lưu, lượt bấm của bài viết và của Trang, hãy tick **Đọc số liệu bài viết (lượt tiếp cận, lượt lưu)** trên form trước khi bấm Vào bằng Facebook. Ô này xin thêm quyền `read_insights`. App Meta phải có quyền đó trước, không thì Facebook báo `Invalid Scopes: read_insights` và từ chối cả lần đăng nhập. Vì thế ô này để trống sẵn.

Cách thêm quyền: vào developers.facebook.com, mở app của bạn, mục **Use cases**, chọn **Manage everything on your Page**, bấm **Customize**, tìm `read_insights` rồi bấm **Add**. Xong thì quay lại tick ô và đăng nhập Facebook.

Trang đã nối thì bấm **Đổi token**, tick ô này rồi đăng nhập lại. Bảng kiểm tra có dòng **Đọc số liệu bài viết** cho biết token Trang đã có quyền chưa.

## Bình luận Fanpage

Naota hiện bình luận giống cách Pancake làm: **mỗi bình luận gốc dưới bài viết là một hội thoại riêng** trong tab Hội thoại. Các trả lời bên dưới bình luận đó (của khách khác hay của Page) được gom chung vào hội thoại ấy. Bạn gõ trả lời trong tab Hội thoại thì câu đó hiện **công khai ngay dưới bình luận gốc** trên Facebook. Gửi kèm ảnh được, file khác thì không (bình luận chỉ nhận ảnh).

Thêm vài điểm cũng giống Pancake:

- **Hội thoại mang tên khách** đã viết bình luận gốc (bài viết vẫn hiện ở thẻ trên đầu cuộc chat). Bạn tự đổi tên thì tên bạn đặt được giữ. Facebook không gửi kèm tên thì Naota tự đọc tên người bình luận bằng quyền của Trang.
- **Mỗi bình luận hiện tên người viết**, và dưới mỗi bình luận có hai nút:
  - **Đáp lại**: ô nhập ghi rõ bạn đang trả lời ai, câu gửi đi nằm ngay dưới đúng bình luận đó. Instagram chỉ cho trả lời dưới bình luận gốc, nên Naota gắn `@tên` của người đó vào đầu câu.
  - **Nhắn riêng**: mở chat Messenger (hoặc tin nhắn Instagram) riêng với người đó, tách hẳn khỏi hội thoại bình luận. Chưa có chat riêng thì khung chat vẫn chuyển sang chat riêng với người đó, ghi rõ **Chưa nhắn riêng gì cho** người đó (cả bạn lẫn A.I.), kèm ô gõ tin đầu tiên. Mũi tên ở đầu khung đưa bạn về bình luận. Gửi xong là mở luôn chat riêng vừa tạo. Một khách vừa bình luận vừa nhắn riêng thì có hai hội thoại: một cho bình luận, một cho tin nhắn riêng.

Mỗi Fanpage chọn một trong ba cách, ở form kết nối hoặc trong danh sách Fanpage đã nối:

- **Để bạn trả lời ở tab Hội thoại** (mặc định): bình luận vào tab Hội thoại, bot không tự trả lời. Bạn vẫn bấm nhờ bot soạn câu trả lời được, như mọi hội thoại khác.
- **Bot trả lời công khai luôn**: bot trả lời như tin nhắn, nhưng được dặn rằng ai cũng đọc được câu trả lời, nên viết ngắn, không nêu thông tin riêng, cần thì mời khách nhắn tin cho Page. Bot không tự nhắn riêng được, nên cũng được dặn không bao giờ nói đã nhắn riêng hay đã gửi gì qua Messenger.
- **Tắt, bỏ qua bình luận**.

Bình luận cần thêm quyền `pages_read_user_content` và `pages_manage_engagement` (nút Vào bằng Facebook tự xin). Bảng kiểm tra có dòng **Nhận bình luận Trang**. Dòng này vàng nghĩa là còn thiếu quyền, hoặc Trang chưa gửi bình luận sang Naota: bấm Vào bằng Facebook lại rồi bấm **Tự sửa**. Thiếu quyền bình luận thì tin nhắn Messenger vẫn chạy bình thường.

## Cách dán token

Khi tự làm, chỗ dễ sai nhất là token: dán token người dùng thay cho token Trang (lỗi 100, lỗi 210), dùng token ngắn hạn chết sau một giờ, hoặc lưu webhook mà chưa tick `messages` nên bot im. Thẻ này làm hộ các bước đó.

1. Trên Meta, tạo app có trường hợp sử dụng Messenger và nối Trang (các bước 1.1 đến 1.3 ở phần "Tạo app Meta" bên dưới, chưa cần bấm Generate).
2. Mở [Graph API Explorer](https://developers.facebook.com/tools/explorer), chọn đúng app, thêm các quyền `pages_show_list`, `pages_messaging`, `pages_manage_metadata`, `pages_read_engagement`, bấm **Generate Access Token** rồi tick đúng Trang. Chép chuỗi `EAA...`.
3. Mở Naota bằng tên miền HTTPS, vào **Kết nối dữ liệu**, thẻ **Nối với Meta**, bấm **Nối một Fanpage**, rồi bấm **Không đăng nhập, dán token**. Dán App ID, App secret, Page ID và token vừa chép, bấm **Nối vào và thử**.
4. Naota đổi sang token Trang không hết hạn, khai webhook của app với `messages`, `messaging_postbacks` và `message_echoes` (để bot thấy file nhân viên gửi từ hộp thư Trang), gắn Trang vào app, lưu kênh, rồi hiện bảng kiểm tra từng dòng xanh hoặc đỏ kèm cách sửa.
5. Vào **Chatbot**, tab **Bot** để tạo bot cho kênh vừa nối (xem phần "Gắn bot").

Brain nào cũng thấy đủ các Trang đã nối trên thẻ này. Mỗi Trang đã nối có nút **Kiểm lại**, **Tự sửa** (khai lại webhook và gắn lại Trang) và **Đổi token**. Khi bot im, bộ não nào cũng gọi được tool `messenger_check` và `messenger_repair`.

Muốn Naota nhắn khách ngay từ khung chat ("trả lời chị Lan là còn size M") thì bộ não dùng `inbox_find` để tìm cuộc chat và `inbox_reply` để gửi, đi đúng Page hoặc Instagram của cuộc đó. `inbox_reply` gửi được cả ảnh và file có sẵn trong brain ("gửi chị Lan bảng giá trong attachments"). Messenger chỉ nhận tin trong 24 giờ kể từ tin cuối của khách. Việc xác minh doanh nghiệp và nộp duyệt `pages_messaging` vẫn phải làm trên trang Meta.

Cách làm tay ở dưới vẫn dùng được.

## Tạo app Meta (làm một lần)

1. Mở [developers.facebook.com/apps](https://developers.facebook.com/apps), bấm **Create app**. Chọn mục đích nhắn tin với khách trên Messenger, gắn với Business portfolio của bạn.
2. Trong app, vào **Messenger → Messenger API settings**.
3. Ở mục **Generate access tokens**, bấm **Connect** (hoặc **Add Page**), chọn Fanpage, rồi bấm **Generate** để lấy **Page access token**. Chép lại.
4. Vào **App settings → Basic**, bấm **Show** ở **App secret**. Chép lại.
5. Lấy **Page ID**: nó hiện ngay cạnh tên Page ở bước 3, hoặc ở mục Giới thiệu → Minh bạch trang của Fanpage.

## Thêm tài khoản Messenger trong Naota

> Đã nối Fanpage ở thẻ Nối với Meta trên trang Kết nối dữ liệu thì **bỏ qua phần này**: Trang đó đã có sẵn trong danh sách kênh, sang thẳng phần "Gắn bot". Thẻ đó cũng hiện Link webhook và Mã kiểm tra (Verify token) nếu bạn cần dán tay.

1. Mở Naota **bằng tên miền HTTPS** (không dùng localhost hay IP), vào trang **Chatbot**, tab **Kênh**, bấm **Thêm kênh**, chọn **Messenger**, rồi bấm **Mở ô Messenger**. Naota đưa bạn tới form **Nối Fanpage Facebook** ở trang Kết nối dữ liệu.
2. Form hiện **Link webhook** và **Mã kiểm tra (Verify token)**. Quay lại app Meta, mục **Configure webhooks** của Messenger: dán hai thứ này vào Callback URL và Verify token, bấm **Verify and save**. Tick ba trường **messages**, **messaging_postbacks** và **message_echoes**.
3. Về Naota, bấm **Không đăng nhập, dán token**, điền **App ID**, **App secret**, **Page ID**, dán Page access token vào ô **Token**, rồi bấm **Nối vào và thử**.

## Gắn bot

- **Dùng lại bot đang trực Zalo:** mở bot đó ở trang Chatbot, bấm **Sửa**, tick thêm tài khoản Messenger vừa tạo, bấm **Lưu**. Bot sẽ trả lời cả Zalo lẫn Messenger bằng cùng một Agent và cùng giờ trực.
- **Hoặc tạo bot mới** chỉ dành cho Messenger.

Rồi bật bot. Lúc bật, Naota tự đăng ký Page với webhook của app, bạn không phải làm tay. Có lỗi thì thẻ bot báo bằng lời. Nếu token thiếu quyền để tự đăng ký, bot vẫn chạy và thẻ bot nhắc bạn gắn tay một lần: vào app Meta, Messenger, Webhooks, bấm **Add Subscriptions** cho Page.

## Thử, rồi mở cho mọi người

- Khi app còn ở chế độ phát triển, **chỉ người có vai trò trong app** (admin, developer, tester) được trả lời. Hãy thử bằng chính tài khoản Facebook của bạn: nhắn cho Page một câu.
- Muốn bot trả lời **mọi người** thì chuyển app sang chế độ **Live**. Meta đòi một link chính sách quyền riêng tư: dùng **Link trang quyền riêng tư** mà Naota hiện ở form kết nối.
- Theo tài liệu của Meta, app chỉ nhắn tin cho **Fanpage của chính bạn** thì không cần App Review. Dù vậy có người vẫn gặp lỗi khi bot trả lời người lạ dù app đã Live, nên hãy thử bằng **một nick Facebook không có vai trò gì trong app**. Meta vẫn chặn thì nộp **App Review** cho quyền **pages_messaging** (thường kèm xác minh doanh nghiệp). Mẫu hồ sơ ở [hướng dẫn từng bước, mục 5.3](31-messenger-tung-buoc.md).
- **Dấu hiệu app chưa có quyền nâng cao:** tab Hội thoại chỉ có tin "Nhân viên" (tin Page tự trả lời, tin chào, tin nhân viên gõ tay), tên khách hiện thành dãy số, còn tin của người có vai trò trong app hoặc Page thì vẫn về. Khi đó Meta **không gửi tin của khách thường về Naota**, kể cả khi app đã Live (theo báo cáo thực tế). Naota không sửa được việc này từ phía mình: phải xin **Advanced Access** cho `pages_messaging`.

## Lỗi hay gặp

- **"quá 24 giờ kể từ tin cuối"**: khách nhắn đã hơn một ngày. Đợi khách nhắn lại, hoặc trả lời từ Meta Business Suite.
- **"app chưa có quyền nhắn tin cho người ngoài (200)"**: app còn ở chế độ phát triển, hoặc Meta đòi App Review. Chuyển app sang Live; vẫn bị thì nộp xét duyệt pages_messaging.
- **Facebook báo URL bị chặn khi đăng nhập**: chưa dán Địa chỉ trả về vào app. Chép Địa chỉ trả về ở form, dán vào Valid OAuth Redirect URIs của Facebook Login.
- **"app chưa có quyền trả lời bình luận"**: thiếu quyền pages_manage_engagement. Bấm Vào bằng Facebook lại và đồng ý đủ quyền.
- **"Page access token hết hạn hoặc sai (190)"**: token tạm, hoặc đã bị thu hồi. Tạo lại token ở bước 3 phần "Tạo app Meta", dán lại vào tài khoản kênh.
- **"Naota chưa tự gắn được Page vào webhook"**: token thiếu quyền pages_manage_metadata. Page đã gắn tay thì bot vẫn chạy. Chưa gắn thì bấm Add Subscriptions cho Page ở Messenger, Webhooks, hoặc tạo lại token khi bạn đang là quản trị viên Page.
- **"App secret không khớp với app đã tạo Page access token"**: bạn chép App secret của một app khác. Lấy lại App secret ở App settings, Basic của đúng app đã tạo token. Secret sai thì Meta gửi tin tới mà Naota không tin được chữ ký, nên Naota chặn ngay từ lúc lưu.
- **Meta báo không xác minh được webhook**: Callback URL không phải HTTPS, hoặc sai mã. Mở Naota bằng tên miền HTTPS rồi lấy lại địa chỉ ở form.
