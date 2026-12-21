# Nối Fanpage với Naota, đi từng bước (tin nhắn, bình luận, đăng bài)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/31-messenger-step-by-step.md)*

Bài này chỉ từng cú bấm, viết cho người làm lần đầu. Lần đầu mất chừng 20 phút, phần lớn là cài đặt app trên trang của Meta. Về sau thêm Trang mới chỉ còn vài cú bấm.

> **Nối một lần, dùng được cả ba việc:** bot trả lời tin nhắn, bot trả lời bình luận, và Naota đăng bài lên Fanpage (khi bạn nhờ, hoặc tự động theo lịch). Trong Naota, mọi thao tác nằm ở một chỗ duy nhất: thẻ **Facebook Messenger** trên trang **Kết nối**. Nối xong, Fanpage tự hiện trong danh sách kênh của trang Chatbot. Không phải thêm lại ở chỗ nào khác.

Trước khi làm, cần có:

- Naota mở được bằng **tên miền HTTPS** (xem Cài đặt, mục Truy cập từ xa). Meta không gửi tin tới localhost hay tới địa chỉ IP.
- Một tài khoản Facebook là **quản trị viên** của Fanpage.
- Một app Meta của riêng bạn. Chưa có thì làm Phần 0. Nếu đã có app (ví dụ app bạn tạo cho thẻ Facebook Trang trong store) thì dùng lại được và bỏ qua Phần 0: một app phục vụ được mọi Fanpage của bạn.

> **Giữ bí mật:** ai có App secret hay token là điều khiển được Fanpage của bạn. Đừng gửi cho ai, và đừng chụp màn hình lúc chúng đang hiện.

---

## Các phần trong bài

Làm một lần trên trang Meta:

- Phần 0. Tạo app Meta (chỉ khi chưa có).
- Phần 1. Thêm Messenger và các quyền cần dùng.
- Phần 2. Khai Facebook Login và hai địa chỉ của Naota.

Làm trong Naota:

- Phần 3. Bấm Đăng nhập Facebook, chọn Fanpage.
- Phần 4. Gắn bot vào kênh vừa nối.

Mở cho khách thật:

- Phần 5. Chuyển app sang Live rồi thử.

Nếu nút Đăng nhập Facebook báo lỗi, xem [cách dán token](#khi-nút-đăng-nhập-facebook-không-chạy-dán-token) ở cuối bài.

---

## Phần 0. Tạo app Meta (chỉ khi chưa có)

App Meta giống một tờ giấy phép, cho Naota nói chuyện với Facebook thay bạn. Tạo miễn phí, làm một lần.

1. Mở [developers.facebook.com](https://developers.facebook.com) và đăng nhập bằng tài khoản Facebook đang quản trị Fanpage.
2. Lần đầu vào, Meta mời bạn đăng ký làm nhà phát triển. Bấm **Bắt đầu**, xác minh số điện thoại hoặc email, rồi chọn vai trò nào cũng được (ví dụ "Chủ doanh nghiệp").
3. Vào **Ứng dụng của tôi**, bấm **Tạo ứng dụng**.
4. Đặt **tên ứng dụng** tuỳ ý (ví dụ tên shop thêm chữ "Bot"), điền email liên hệ, bấm **Tiếp**.
5. Ở bước chọn trường hợp sử dụng, chọn **Tương tác với khách hàng trên Messenger from Meta**, nằm trong nhóm Nhắn tin doanh nghiệp. Không thấy mục này thì chọn **Khác**, rồi chọn loại **Doanh nghiệp**.
6. Ở bước chọn Danh mục doanh nghiệp (Business portfolio), chọn danh mục đang quản lý Fanpage. Chưa có thì chọn "Tôi chưa muốn kết nối". Bấm **Tạo ứng dụng**, và nhập lại mật khẩu Facebook nếu được hỏi.

Tới đây bạn đã có một app, nhưng nó chưa làm được gì. Phần 1 sẽ thêm quyền cho nó.

**Cách tìm Page ID của Fanpage:** mở Fanpage, vào **Giới thiệu, Minh bạch về Trang**. Dòng **ID Trang** là một dãy số. Nếu đi đường Đăng nhập Facebook thì không cần Page ID, vì Naota tự liệt kê các Trang.

---

## Phần 1. Thêm Messenger và các quyền cần dùng

Vào **developers.facebook.com**, chọn **Ứng dụng của tôi**, chọn app của bạn, rồi mở **Trường hợp sử dụng**.

**1.1. Thêm Messenger**

1. Bấm **Thêm trường hợp sử dụng**, lọc theo "Nhắn tin doanh nghiệp".
2. Tick **Tương tác với khách hàng trên Messenger from Meta** rồi bấm **Lưu**.

Trường hợp sử dụng này đã có sẵn ba quyền: nhắn tin (`pages_messaging`), xem danh sách Trang (`pages_show_list`) và gắn Trang vào app (`pages_manage_metadata`).

**1.2. Thêm quyền đọc, trả lời bình luận và đăng bài**

1. Ở dòng **Quản lý mọi thứ trên Trang**, bấm **Tùy chỉnh**.
2. Bấm **Thêm** cho từng quyền trong 4 quyền sau:
   - `pages_read_engagement`: đọc bài viết và bình luận;
   - `pages_read_user_content`: đọc nội dung do khách viết;
   - `pages_manage_engagement`: trả lời bình luận;
   - `pages_manage_posts`: đăng bài, ảnh, video, sửa và xoá bài.
3. Nếu có hộp hỏi về "ảnh hưởng trường hợp sử dụng khác" thì bấm **Add**.

Làm đúng thì quyền nào cũng hiện **Sẵn sàng thử nghiệm**. Thiếu quyền nào thì lúc đăng nhập Facebook sẽ gặp lỗi "Invalid Scopes", kèm tên quyền bị thiếu.

---

## Phần 2. Khai Facebook Login và hai địa chỉ của Naota

**2.1. Lấy hai địa chỉ trong Naota**

1. Mở Naota bằng tên miền HTTPS, vào trang **Kết nối**, tìm thẻ **Facebook Messenger**, bấm **Kết nối**.
2. Form hiện sẵn hai dòng, dòng nào cũng có nút **Chép**:
   - **Địa chỉ quay về**, dạng `https://<tên-miền-Naota-của-bạn>/messenger/oauth/callback`;
   - **Link chính sách quyền riêng tư**, dạng `https://<tên-miền-Naota-của-bạn>/messenger/privacy`.
3. Cứ để form mở. Lát nữa bạn quay lại điền tiếp.

**2.2. Đưa Địa chỉ quay về vào Facebook Login**

1. Trong app Meta, tìm mục **Facebook Login** ở menu bên trái. Mục này có thể tên là **Facebook Login for Business** hoặc **Đăng nhập Facebook cho doanh nghiệp**. Chưa có thì bấm **Thêm sản phẩm** (hoặc **Thêm trường hợp sử dụng**) rồi chọn nó.
2. Mở **Cài đặt** của Facebook Login.
3. Xem hai công tắc **Đăng nhập OAuth ứng dụng khách** và **Đăng nhập OAuth trên web** đều đang **Bật**. Mặc định là bật sẵn.
4. Ở ô **URI chuyển hướng OAuth hợp lệ** (Valid OAuth Redirect URIs), dán **Địa chỉ quay về** vừa chép. Phải đúng từng ký tự.
5. Bấm **Lưu thay đổi**.

Bỏ bước này thì lúc bấm Đăng nhập Facebook sẽ gặp lỗi "URL bị chặn".

**2.3. Điền thông tin cơ bản của app**

Vào **Cài đặt ứng dụng, Thông tin cơ bản**:

1. Dán **Link chính sách quyền riêng tư** của Naota vào cả hai ô **URL chính sách quyền riêng tư** và **Hướng dẫn xoá dữ liệu người dùng**. Naota tự phục vụ trang này trên tên miền của bạn.
2. Chọn **Hạng mục** (Category) và **Biểu tượng ứng dụng** (App icon), chọn sao cho hợp với shop.
3. Bấm **Lưu thay đổi**.
4. Chép hai thứ trên trang này để dùng ở Phần 3: **ID ứng dụng** (App ID) và **Khoá bí mật của ứng dụng** (App secret, bấm **Hiển thị** để xem, đủ 32 ký tự).

---

## Phần 3. Bấm Đăng nhập Facebook, chọn Fanpage

Quay lại form Facebook Messenger trong Naota (form đang mở từ Phần 2.1):

1. Điền **App ID** và **App secret**.
2. Ở ô **Bình luận Fanpage**, chọn một trong ba cách:
   - **Hiện ở Hộp thư, bạn trả lời** (mặc định): mỗi bình luận gốc thành một cuộc hội thoại trong Hộp thư. Bạn tự trả lời, hoặc nhờ bot soạn.
   - **Bot tự trả lời công khai**: bot trả lời ngay dưới bình luận.
   - **Tắt**: bỏ qua mọi bình luận.
3. Bấm **Đăng nhập Facebook**. Một tab Facebook mở ra. Trong tab đó:
   - đăng nhập bằng tài khoản đang quản trị Fanpage;
   - bấm **Chỉnh sửa cài đặt** (hoặc **Chọn Trang**), tick các Fanpage muốn nối;
   - đồng ý **mọi** quyền Facebook hỏi, đừng tắt quyền nào;
   - xong thì tab hiện "Đã đăng nhập Facebook" rồi tự đóng.
4. Về lại tab Naota. Danh sách Fanpage hiện ra, mặc định tick hết. Bỏ tick Trang nào không muốn nối, rồi bấm **Kết nối các Trang đã chọn**.

Naota tự làm nốt phần còn lại cho từng Trang: lấy token Trang không bao giờ hết hạn, khai webhook vào app Meta, đăng ký nhận tin nhắn và bình luận, rồi hiện bảng kiểm tra.

- Dòng xanh: xong.
- Dòng vàng: chỉ là lời nhắc, bot vẫn chạy.
- Dòng đỏ: có cách sửa ngay bên dưới, hoặc bấm **Sửa tự động** trong danh sách Fanpage.

> Nếu trình duyệt chặn mở tab mới, dưới nút sẽ hiện link **Mở trang đăng nhập Facebook**. Bấm vào link đó.

---

## Phần 4. Gắn bot vào kênh vừa nối

Chưa có bot thì Naota chưa nhận tin, và Hộp thư cũng trống.

1. Vào **Chatbot, Bot**. Tạo bot mới, hoặc bấm **Sửa** ở bot đang có (ví dụ bot đang trực Zalo).
2. Tick kênh Messenger vừa nối. Kênh đã có sẵn trong danh sách, không cần bấm **Thêm kênh**.
3. Bấm **Lưu** rồi bật bot.

Một bot trực được nhiều kênh cùng lúc (nhiều Fanpage, cả Zalo), dùng chung một Agent và một khung giờ trực. Mỗi bot trực được tối đa **100 Fanpage**. Instagram đi kèm Trang nên tính chung vào số đó. Các kênh khác thì mỗi bot tối đa 20 tài khoản.

**Về việc đăng bài:** không phải cài thêm gì. Cứ nhắn Naota, ví dụ "đăng bài này lên Fanpage kèm 3 ảnh", hay "8 giờ sáng mỗi ngày đăng một bài giới thiệu sản phẩm". Naota dùng đúng kết nối này. Đăng và sửa bài là việc thật, ai cũng thấy, nên chỉ chạy khi Naota ở mức Toàn quyền.

Muốn đổi cách xử lý bình luận về sau: vào trang **Kết nối**, thẻ Facebook Messenger, bấm **Xem chi tiết**, rồi đổi ô Bình luận Fanpage của từng Trang.

---

## Phần 5. Chuyển app sang Live rồi thử

Khi app còn ở chế độ phát triển, bot chỉ trả lời những người có vai trò trong app (admin, nhà phát triển, người thử nghiệm). Muốn bot trả lời khách thật thì làm tiếp:

**5.1. Bật Live**

Trong app Meta, gạt **Chế độ ứng dụng** từ Phát triển sang **Live**. Meta đòi đủ thông tin ở Phần 2.3. Thiếu ô nào, Meta sẽ chỉ ra.

**5.2. Nhờ người ngoài thử**

Nhờ một người, hoặc dùng một nick Facebook **không có vai trò gì trong app**. Người đó nhắn tin cho Fanpage và bình luận dưới một bài viết. Cả tin nhắn lẫn bình luận phải hiện trong **Hộp thư** của Naota, và bot trả lời được (nếu đã bật).

**5.3. Meta vẫn chặn: xin quyền nâng cao (Advanced Access)**

Theo tài liệu của Meta, app chỉ phục vụ Fanpage của chính bạn thì không cần xét duyệt. Nhưng nếu thử ở 5.2 mà bot vẫn không trả lời được người ngoài, thì các quyền sau cần qua **Xét duyệt ứng dụng**:

- `pages_messaging`;
- `pages_read_engagement`, `pages_read_user_content`, `pages_manage_engagement`;
- `pages_manage_metadata`.

Vào mục "Xét duyệt ứng dụng", chọn **Yêu cầu cấp quyền**, tả cách bạn dùng và quay video demo theo hướng dẫn của Meta.

Trong lúc chờ duyệt, bot có thể **không nhận được tin của khách thường**. Meta chỉ gửi về tin của người có vai trò trong app hay Page, cùng các tin chính Page gửi đi. Khách vẫn nhắn cho Page được, và bạn trả lời tay trong Meta Business Suite. Khi Naota thấy Page đã nhắn cho từ 3 người trở lên mà 24 giờ không nhận được tin nào của họ, nó hiện cảnh báo trên thẻ bot ở trang Chatbot. Cảnh báo tự tắt khi có tin của một khách thường về tới.

**Mẫu hồ sơ cho `pages_messaging`** (viết bằng tiếng Anh, thay tên Page cho đúng):

> *How will this app use pages_messaging?* This permission is used only on our own Facebook Page, "<Tên Page>". Messages that customers send to the Page reach our self-hosted assistant (Naota) through the Messenger webhook and appear in our team inbox. We answer inside the 24-hour standard messaging window, either automatically (questions about our products, prices and opening hours) or by a staff member who reads the conversation first. We only reply to people who wrote to the Page first, and we send no promotional messages outside the 24-hour window.

Video demo dài 1-2 phút, chỉ cần quay màn hình, không cần lồng tiếng:

1. Dùng một nick **không có vai trò** trong app, mở Fanpage trên Messenger và gửi một câu hỏi.
2. Chuyển sang Naota, mở **Hộp thư**: tin của khách vừa hiện ra.
3. Bot trả lời (hoặc nhân viên bấm trả lời trong Hộp thư).
4. Quay lại Messenger của khách: câu trả lời đã tới.

Nếu Meta đòi thì nộp kèm **Xác minh doanh nghiệp**. Duyệt xong, quyền chuyển sang "Quyền truy cập nâng cao", và tin của mọi khách sẽ về Naota. Không phải nối lại.

---

## Thêm một Trang mới

Bấm **Kết nối** trên thẻ Facebook Messenger lần nữa, điền lại App ID và App secret, bấm **Đăng nhập Facebook**, rồi tick Trang mới. Không phải làm lại Phần 0 tới Phần 2. Xong thì tick kênh mới vào bot như Phần 4.

---

## Khi nút Đăng nhập Facebook không chạy: dán token

Dùng cách này khi Phần 3 báo lỗi mà bạn không sửa được. Vẫn phải làm Phần 0, Phần 1 và Phần 2.3. Riêng Phần 2.2 (Facebook Login) thì bỏ qua được.

**A. Lấy token trong Graph API Explorer**

> Đừng dùng nút **Tạo** ở mục 2 của Cài đặt API Messenger. Token tạo ở đó chỉ có quyền nhắn tin, không trả lời được bình luận.

1. Mở [Graph API Explorer](https://developers.facebook.com/tools/explorer).
2. Ở ô **Ứng dụng trên Meta**, chọn app của bạn. Ở ô **Người dùng hoặc Trang**, chọn **Mã người dùng**.
3. Ở phần **Quyền**, thêm đủ 7 quyền: `pages_show_list`, `pages_messaging`, `pages_manage_metadata`, `pages_read_engagement`, `pages_read_user_content`, `pages_manage_engagement`, `pages_manage_posts`.
4. Bấm **Generate Access Token**, rồi **Chỉnh sửa phần cài đặt**. Chọn **áp dụng cho tất cả Trang ở hiện tại và tương lai**, để mọi công tắc **Bật**, rồi bấm **Lưu**.
5. Chép chuỗi `EAA...` trong ô **Mã truy cập**. Token này chỉ dùng được khoảng một giờ, nhưng Naota sẽ tự đổi sang token Trang không hết hạn, nên bạn không phải gia hạn.

**B. Dán vào Naota**

1. Trên form Facebook Messenger, điền **App ID** và **App secret**.
2. Bấm **Dán token thay vì đăng nhập**. Điền **Page ID** (cách tìm ở cuối Phần 0) và dán **token**.
3. Bấm **Kết nối và kiểm tra**. Naota làm phần còn lại giống như Phần 3.

Sau đó làm tiếp Phần 4 và Phần 5.

---

## Bảng kiểm tra báo webhook đỏ: tự khai bằng tay

Thường thì Naota tự khai được webhook. Chỉ làm phần này khi dòng **Webhook của app** hoặc **Trang gắn với app** vẫn đỏ sau khi đã bấm **Sửa tự động**.

Trong app Meta, vào **Trường hợp sử dụng, Messenger from Meta, Tùy chỉnh, Cài đặt API Messenger**.

1. **Cấu hình webhook (mục 1):** ở ô **URL gọi lại**, dán **Địa chỉ webhook**. Ở ô **Xác minh mã**, dán **Mã xác minh**. Cả hai có trên form Facebook Messenger, mỗi dòng có nút Chép. Bấm **Xác minh và lưu**.
2. **Đăng ký sự kiện cho Trang (mục 2):** ở dòng của Trang, bấm **Thêm đăng ký**. Chỉ tick đúng 4 trường: `messages`, `messaging_postbacks`, `message_echoes`, `feed`. Bấm **Confirm**.
   - `message_echoes` giúp bot thấy những tin và file nhân viên gửi cho khách từ hộp thư của Trang.
   - Đừng tick hết: các trường thừa sẽ gửi về những sự kiện Naota không xử lý.

Xong thì quay lại thẻ Messenger, bấm **Kiểm tra** ở Trang đó.

---

## Lỗi hay gặp

- **Facebook báo "URL bị chặn" khi đăng nhập.** Chưa dán Địa chỉ quay về vào Facebook Login. Làm lại Phần 2.2 và dán đúng từng ký tự.
- **Facebook báo "Invalid Scopes" kèm tên quyền.** App chưa có quyền đó. Làm Phần 1, thêm đủ quyền rồi đăng nhập lại.
- **Naota báo "App ID hoặc App secret không đúng".** Chép nhầm, hoặc lấy App secret của một app khác. Chép lại cả hai ở Cài đặt ứng dụng, Thông tin cơ bản.
- **Naota báo tài khoản không quản lý Fanpage nào.** Lúc đăng nhập bạn chưa tick Trang. Đăng nhập Facebook lại, bấm Chỉnh sửa cài đặt, tick đúng Trang.
- **Đã nối mà khách nhắn bot vẫn im.** Chưa gắn bot, hoặc app vẫn ở chế độ phát triển. Làm Phần 4 và Phần 5.
- **Naota báo chưa có quyền đăng bài.** Trang được nối từ trước bản 1.1.0, hoặc chưa thêm quyền `pages_manage_posts`. Thêm quyền ở Phần 1.2, rồi Đăng nhập Facebook lại trên thẻ Messenger.
- **Tin nhắn về được mà bình luận không về.** Thiếu quyền bình luận, hoặc ô Bình luận Fanpage đang Tắt. Thêm quyền ở Phần 1.2 rồi đăng nhập lại, hoặc đổi ô Bình luận Fanpage.
- **Bình luận vào Hộp thư mà bot không trả lời.** Ô Bình luận Fanpage đang chọn "Hiện ở Hộp thư". Đổi sang "Bot tự trả lời công khai" nếu muốn bot trả lời.
- **Bảng kiểm tra báo webhook đỏ.** Naota chưa khai được webhook. Bấm Sửa tự động. Vẫn đỏ thì làm tay theo mục ngay phía trên.
