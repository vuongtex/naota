# Nối Fanpage với Naota, đi từng bước (tin nhắn, bình luận, đăng bài)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/31-messenger-step-by-step.md)*

Bài này dành cho người làm lần đầu. Mỗi bước là một cú bấm. Lần đầu mất khoảng 20 phút, chủ yếu là cài đặt trên trang của Meta. Những lần sau, thêm một Fanpage mới chỉ còn vài cú bấm.

> **Nối một lần, dùng cho ba việc:** bot trả lời tin nhắn, bot trả lời bình luận, và Naota đăng bài lên Fanpage (khi bạn nhờ, hoặc tự đăng theo lịch). Trong Naota, mọi thao tác nằm ở một chỗ: thẻ **Nối với Meta** trên trang **Kết nối dữ liệu**. Nối xong, Fanpage tự có mặt trong danh sách kênh của trang **Chatbot**. Bạn không phải thêm lại ở đâu nữa.

Bạn cần chuẩn bị:

- Naota mở được bằng **tên miền có HTTPS** (xem phần Cài đặt, mục Truy cập từ xa). Meta không gửi tin về localhost hay về một địa chỉ IP trần.
- Một tài khoản Facebook là **quản trị viên** của Fanpage.
- Một app Meta của riêng bạn. Chưa có thì làm Phần 0. Đã có app rồi (ví dụ app bạn tạo cho thẻ Facebook Trang trong Kho) thì dùng lại và bỏ qua Phần 0. Một app dùng được cho mọi Fanpage của bạn.

> **Giữ kín:** ai có App secret hay token của bạn là điều khiển được Fanpage. Đừng gửi cho ai. Đừng chụp màn hình khi chúng đang hiện.

---

## Bài này có những phần nào

Làm một lần trên trang của Meta:

- Phần 0. Tạo app Meta (chỉ khi chưa có).
- Phần 1. Thêm Messenger và các quyền.
- Phần 2. Cài Facebook Login và dán hai địa chỉ của Naota.

Làm trong Naota:

- Phần 3. Bấm Vào bằng Facebook, chọn Fanpage.
- Phần 4. Gắn bot vào kênh vừa nối.

Mở cho khách thật:

- Phần 5. Chuyển app sang Live, rồi thử.

Nút Vào bằng Facebook báo lỗi? Xem [cách dán token](#khi-nút-vào-bằng-facebook-không-chạy-dán-token) ở cuối bài.

---

## Phần 0. Tạo app Meta (chỉ khi chưa có)

App Meta giống một tấm giấy phép. Nó cho phép Naota nói chuyện với Facebook thay bạn. Tạo app không mất tiền, và chỉ làm một lần.

1. Mở [developers.facebook.com](https://developers.facebook.com). Đăng nhập bằng tài khoản Facebook đang quản trị Fanpage.
2. Lần đầu vào, Meta mời bạn đăng ký làm nhà phát triển. Bấm **Bắt đầu**. Xác minh số điện thoại hoặc email. Chọn vai trò nào cũng được, ví dụ "Chủ doanh nghiệp".
3. Mở **Ứng dụng của tôi** và bấm **Tạo ứng dụng**.
4. Đặt tên ứng dụng tuỳ ý, ví dụ tên shop thêm chữ "Bot". Điền email liên hệ. Bấm **Tiếp**.
5. Meta hỏi bạn dùng app để làm gì. Chọn **Tương tác với khách hàng trên Messenger from Meta** (trong nhóm Nhắn tin doanh nghiệp). Không thấy dòng này thì chọn **Khác**, rồi chọn loại **Doanh nghiệp**.
6. Meta hỏi Danh mục doanh nghiệp (Business portfolio). Chọn danh mục đang quản lý Fanpage. Chưa có thì chọn "Tôi chưa muốn kết nối". Bấm **Tạo ứng dụng**. Meta hỏi mật khẩu Facebook thì nhập lại.

Bây giờ bạn đã có app. Nhưng app chưa có quyền gì. Phần 1 sẽ thêm quyền.

**Tìm Page ID của Fanpage:** mở Fanpage, vào **Giới thiệu**, rồi **Minh bạch về Trang**. Dãy số ở dòng **ID Trang** là Page ID. Đi đường Vào bằng Facebook thì bạn không cần số này, vì Naota tự liệt kê các Trang.

---

## Phần 1. Thêm Messenger và các quyền

Vào **developers.facebook.com**, mở **Ứng dụng của tôi**, chọn app của bạn, rồi mở mục **Trường hợp sử dụng**.

**1.1. Thêm Messenger**

1. Bấm **Thêm trường hợp sử dụng**. Lọc theo "Nhắn tin doanh nghiệp".
2. Tick **Tương tác với khách hàng trên Messenger from Meta**, rồi bấm **Lưu**.

Mục này có sẵn ba quyền:

- `pages_messaging`: nhắn tin;
- `pages_show_list`: xem danh sách Trang;
- `pages_manage_metadata`: gắn Trang vào app.

**1.2. Thêm quyền cho bình luận và đăng bài**

1. Ở dòng **Quản lý mọi thứ trên Trang**, bấm **Tùy chỉnh**.
2. Bấm **Thêm** cho từng quyền dưới đây (4 quyền):
   - `pages_read_engagement`: đọc bài viết và bình luận;
   - `pages_read_user_content`: đọc những gì khách viết;
   - `pages_manage_engagement`: trả lời bình luận;
   - `pages_manage_posts`: đăng bài, ảnh, video, sửa và xoá bài.
3. Hiện hộp hỏi về "ảnh hưởng trường hợp sử dụng khác" thì bấm **Add**.

Làm đúng thì mỗi quyền hiện chữ **Sẵn sàng thử nghiệm**. Thiếu quyền nào, lúc đăng nhập Facebook bạn sẽ gặp lỗi "Invalid Scopes" kèm tên quyền đó.

---

## Phần 2. Cài Facebook Login và dán hai địa chỉ của Naota

**2.1. Lấy hai địa chỉ từ Naota**

1. Mở Naota bằng tên miền HTTPS. Vào trang **Kết nối dữ liệu**, tìm thẻ **Nối với Meta**, bấm **Nối một Fanpage** (nếu đã nối trước đó thì bấm **Nối thêm Fanpage**).
2. Form **Nối Fanpage Facebook** hiện ra, có sẵn hai dòng. Mỗi dòng có nút **Chép lại**:
   - **Địa chỉ trả về**, dạng `https://<tên-miền-Naota-của-bạn>/messenger/oauth/callback`;
   - **Link trang quyền riêng tư**, dạng `https://<tên-miền-Naota-của-bạn>/messenger/privacy`.
3. Để form đó mở. Lát nữa bạn quay lại điền tiếp.

**2.2. Dán Địa chỉ trả về vào Facebook Login**

1. Trong app Meta, tìm mục **Facebook Login** ở menu bên trái. Mục này có thể tên là **Facebook Login for Business** hoặc **Đăng nhập Facebook cho doanh nghiệp**. Chưa có thì bấm **Thêm sản phẩm** (hoặc **Thêm trường hợp sử dụng**) và chọn nó.
2. Mở **Cài đặt** của Facebook Login.
3. Xem hai công tắc **Đăng nhập OAuth ứng dụng khách** và **Đăng nhập OAuth trên web**. Cả hai phải **Bật**. Thường thì đã bật sẵn.
4. Dán **Địa chỉ trả về** vào ô **URI chuyển hướng OAuth hợp lệ** (Valid OAuth Redirect URIs). Phải đúng từng chữ.
5. Bấm **Lưu thay đổi**.

Quên bước này thì khi bấm Vào bằng Facebook, bạn sẽ gặp lỗi "URL bị chặn".

**2.3. Điền thông tin cơ bản của app**

Mở **Cài đặt ứng dụng**, rồi **Thông tin cơ bản**:

1. Dán **Link trang quyền riêng tư** của Naota vào hai ô: **URL chính sách quyền riêng tư** và **Hướng dẫn xoá dữ liệu người dùng**. Naota tự lo trang này trên tên miền của bạn.
2. Chọn **Hạng mục** (Category) và **Biểu tượng ứng dụng** (App icon) cho hợp với shop.
3. Bấm **Lưu thay đổi**.
4. Chép lại hai thứ trên trang này, Phần 3 sẽ cần:
   - **ID ứng dụng** (App ID);
   - **Khoá bí mật của ứng dụng** (App secret). Bấm **Hiển thị** để thấy. Chuỗi này có đủ 32 ký tự.

---

## Phần 3. Bấm Vào bằng Facebook, chọn Fanpage

Quay lại form trong Naota (form bạn để mở từ Phần 2.1):

1. Điền **App ID** và **App secret**.
2. Ở ô **Bình luận trên Fanpage**, chọn một trong ba cách:
   - **Đưa vào Hộp thư để bạn trả lời** (mặc định): mỗi bình luận gốc thành một cuộc hội thoại trên trang Chatbot. Bạn tự trả lời, hoặc nhờ bot viết giúp.
   - **Bot trả lời công khai luôn**: bot trả lời ngay dưới bình luận, ai cũng thấy.
   - **Tắt, bỏ qua bình luận**: Naota bỏ qua mọi bình luận.
3. Bấm **Vào bằng Facebook**. Một tab Facebook mở ra. Trong tab đó:
   - đăng nhập bằng tài khoản đang quản trị Fanpage;
   - bấm **Chỉnh sửa cài đặt** (hoặc **Chọn Trang**) và tick những Fanpage muốn nối;
   - đồng ý **hết** các quyền Facebook hỏi, đừng tắt quyền nào;
   - xong thì tab báo "Đã đăng nhập Facebook" và tự đóng.
4. Quay về tab Naota. Danh sách Fanpage hiện ra, tất cả đã được tick. Bỏ tick Trang bạn không muốn nối. Bấm **Nối các Trang bạn đã tick**.

Phần còn lại Naota tự làm cho từng Trang:

- lấy token Trang không bao giờ hết hạn;
- khai webhook vào app Meta;
- đăng ký nhận tin nhắn và bình luận;
- hiện bảng kiểm tra.

Đọc bảng kiểm tra thế này:

- Dòng xanh: đã xong.
- Dòng vàng: chỉ là lời nhắc, bot vẫn chạy.
- Dòng đỏ: có cách sửa ngay bên dưới. Hoặc bấm **Tự sửa** trong danh sách Fanpage.

> Trình duyệt chặn không cho mở tab mới? Dưới nút sẽ hiện link **Mở trang để đăng nhập Facebook**. Bấm vào link đó.

---

## Phần 4. Gắn bot vào kênh vừa nối

Chưa có bot thì Naota chưa nhận tin của khách, và trang Chatbot cũng chưa có hội thoại nào.

1. Mở trang **Chatbot**, tab **Các bot**. Bấm **Tạo bot**, hoặc bấm **Chỉnh** ở một bot đang có (ví dụ bot đang trực Zalo).
2. Tick kênh Messenger vừa nối. Kênh đã có sẵn trong danh sách, bạn không cần bấm **Nối thêm kênh**.
3. Bấm **Lưu lại**, rồi bật bot.

Một bot trực được nhiều kênh cùng lúc: nhiều Fanpage, cả Zalo. Các kênh dùng chung một Agent và một khung giờ trực. Mỗi bot trực được tối đa **100 Fanpage**. Instagram đi theo Trang, nên tính chung vào con số đó. Các kênh khác thì mỗi bot tối đa 20 tài khoản.

**Đăng bài lên Fanpage:** không cần cài thêm gì. Cứ nhắn Naota, ví dụ "đăng bài này lên Fanpage kèm 3 ảnh", hay "mỗi sáng 8 giờ đăng một bài giới thiệu sản phẩm". Naota dùng chính kết nối này. Đăng và sửa bài là việc thật, ai cũng thấy, nên Naota chỉ làm khi đang ở mức **Toàn quyền**.

Muốn đổi cách xử lý bình luận về sau: vào trang **Kết nối dữ liệu**, thẻ **Nối với Meta**, bấm **Mở chi tiết**, rồi đổi ô **Bình luận trên Fanpage** của từng Trang.

---

## Phần 5. Chuyển app sang Live, rồi thử

Khi app còn ở chế độ phát triển, bot chỉ trả lời người có vai trò trong app (quản trị viên, nhà phát triển, người thử nghiệm). Muốn bot trả lời khách thật, làm tiếp các bước sau.

**5.1. Bật Live**

Trong app Meta, gạt **Chế độ ứng dụng** từ Phát triển sang **Live**. Meta cần đủ thông tin ở Phần 2.3. Thiếu ô nào, Meta sẽ chỉ cho bạn.

**5.2. Nhờ người ngoài thử**

Nhờ một người khác, hoặc dùng một nick Facebook **không có vai trò gì trong app**. Người đó:

1. nhắn tin cho Fanpage;
2. bình luận dưới một bài viết.

Cả tin nhắn lẫn bình luận phải hiện ở tab **Tin nhắn** của trang Chatbot. Nếu bot đang bật, bot phải trả lời được.

**5.3. Meta vẫn chặn: xin quyền nâng cao (Advanced Access)**

Tài liệu của Meta nói: app chỉ phục vụ Fanpage của chính bạn thì không cần xét duyệt. Nhưng nếu thử ở 5.2 mà bot vẫn không trả lời được người ngoài, các quyền sau cần qua **Xét duyệt ứng dụng**:

- `pages_messaging`;
- `pages_read_engagement`, `pages_read_user_content`, `pages_manage_engagement`;
- `pages_manage_metadata`.

Vào mục "Xét duyệt ứng dụng", chọn **Yêu cầu cấp quyền**. Viết vài dòng kể bạn dùng quyền vào việc gì, và quay video demo theo hướng dẫn của Meta.

Trong lúc chờ duyệt, bot có thể **không nhận được tin của khách thường**. Meta chỉ gửi về tin của người có vai trò trong app hay trong Page, và tin do chính Page gửi đi. Khách vẫn nhắn cho Page được. Bạn trả lời tay trong Meta Business Suite.

Naota có cảnh báo cho chuyện này. Khi Page đã nhắn cho từ 3 người trở lên mà 24 giờ không nhận được tin nào của họ, Naota hiện cảnh báo trên thẻ bot ở trang Chatbot. Khi tin của một khách thường về tới, cảnh báo tự tắt.

**Mẫu hồ sơ cho `pages_messaging`** (viết bằng tiếng Anh, thay tên Page cho đúng):

> *How will this app use pages_messaging?* This permission is used only on our own Facebook Page, "<Tên Page>". Messages that customers send to the Page reach our self-hosted assistant (Naota) through the Messenger webhook and appear in our team inbox. We answer inside the 24-hour standard messaging window, either automatically (questions about our products, prices and opening hours) or by a staff member who reads the conversation first. We only reply to people who wrote to the Page first, and we send no promotional messages outside the 24-hour window.

Video demo dài 1 đến 2 phút. Chỉ cần quay màn hình, không cần nói:

1. Dùng một nick **không có vai trò** trong app. Mở Fanpage trên Messenger và gửi một câu hỏi.
2. Chuyển sang Naota, mở tab **Tin nhắn** của trang Chatbot. Tin của khách vừa hiện ra ở đó.
3. Bot trả lời, hoặc nhân viên bấm trả lời ngay trong Naota.
4. Quay lại Messenger của khách. Câu trả lời đã tới.

Meta đòi thì nộp thêm **Xác minh doanh nghiệp**. Duyệt xong, quyền chuyển sang "Quyền truy cập nâng cao", và tin của mọi khách sẽ về Naota. Bạn không phải nối lại.

---

## Thêm một Trang mới

Trên thẻ **Nối với Meta**, bấm **Nối thêm Fanpage**. Điền lại App ID và App secret, bấm **Vào bằng Facebook**, rồi tick Trang mới. Không phải làm lại Phần 0 đến Phần 2. Xong thì tick kênh mới vào bot như ở Phần 4.

---

## Khi nút Vào bằng Facebook không chạy: dán token

Dùng cách này khi Phần 3 báo lỗi mà bạn không sửa được. Bạn vẫn phải làm Phần 0, Phần 1 và Phần 2.3. Riêng Phần 2.2 (Facebook Login) thì bỏ qua được.

**A. Lấy token trong Graph API Explorer**

> Đừng dùng nút **Tạo** ở mục 2 của Cài đặt API Messenger. Token tạo ở đó chỉ nhắn tin được, không trả lời được bình luận.

1. Mở [Graph API Explorer](https://developers.facebook.com/tools/explorer).
2. Ở ô **Ứng dụng trên Meta**, chọn app của bạn. Ở ô **Người dùng hoặc Trang**, chọn **Mã người dùng**.
3. Ở phần **Quyền**, thêm đủ 7 quyền: `pages_show_list`, `pages_messaging`, `pages_manage_metadata`, `pages_read_engagement`, `pages_read_user_content`, `pages_manage_engagement`, `pages_manage_posts`.
4. Bấm **Generate Access Token**, rồi **Chỉnh sửa phần cài đặt**. Chọn **áp dụng cho tất cả Trang ở hiện tại và tương lai**. Để mọi công tắc **Bật**, rồi bấm **Lưu**.
5. Chép chuỗi bắt đầu bằng `EAA...` trong ô **Mã truy cập**. Token này chỉ sống khoảng một giờ. Không sao: Naota tự đổi nó sang token Trang không hết hạn, nên bạn không phải gia hạn.

**B. Dán vào Naota**

1. Trên form Nối Fanpage Facebook, điền **App ID** và **App secret**.
2. Bấm **Không đăng nhập, dán token**. Điền **Mã Page (Page ID)** (cách tìm ở cuối Phần 0) và dán **Mã token**.
3. Bấm **Nối vào và thử**. Naota làm nốt phần còn lại, giống như ở Phần 3.

Sau đó làm tiếp Phần 4 và Phần 5.

---

## Bảng kiểm tra báo webhook đỏ: tự khai bằng tay

Thường thì Naota tự khai webhook được. Chỉ làm phần này khi dòng **Webhook của app** hoặc **Trang gắn với app** vẫn đỏ sau khi bạn đã bấm **Tự sửa**.

Trong app Meta, mở **Trường hợp sử dụng**, chọn **Messenger from Meta**, bấm **Tùy chỉnh**, rồi mở **Cài đặt API Messenger**.

1. **Cấu hình webhook (mục 1).** Dán **Link webhook** vào ô **URL gọi lại**. Dán **Mã kiểm tra** vào ô **Xác minh mã**. Hai thứ này có trên form của Naota, mỗi dòng có nút **Chép lại**. Bấm **Xác minh và lưu**.
2. **Đăng ký sự kiện cho Trang (mục 2).** Ở dòng của Trang, bấm **Thêm đăng ký**. Chỉ tick đúng 4 trường: `messages`, `messaging_postbacks`, `message_echoes`, `feed`. Bấm **Confirm**.
   - `message_echoes` cho bot thấy những tin và file nhân viên gửi cho khách từ hộp thư của Trang.
   - Đừng tick hết. Các trường thừa gửi về những thứ Naota không dùng tới.

Xong thì quay lại thẻ Nối với Meta, bấm **Kiểm lại** ở Trang đó.

---

## Lỗi hay gặp

- **Facebook báo "URL bị chặn" khi đăng nhập.** Bạn chưa dán Địa chỉ trả về vào Facebook Login. Làm lại Phần 2.2, dán đúng từng chữ.
- **Facebook báo "Invalid Scopes" kèm tên một quyền.** App chưa có quyền đó. Làm Phần 1, thêm đủ quyền, rồi đăng nhập lại.
- **Naota báo "App ID hoặc App secret không đúng".** Bạn chép nhầm, hoặc lấy App secret của app khác. Chép lại cả hai ở Cài đặt ứng dụng, Thông tin cơ bản.
- **Naota báo tài khoản không quản lý Fanpage nào.** Lúc đăng nhập, bạn chưa tick Trang. Đăng nhập Facebook lại, bấm Chỉnh sửa cài đặt, tick đúng Trang.
- **Nối rồi mà khách nhắn, bot vẫn im.** Chưa gắn bot, hoặc app vẫn ở chế độ phát triển. Làm Phần 4 và Phần 5.
- **Naota báo chưa có quyền đăng bài.** Trang được nối từ trước bản 1.1.0, hoặc app chưa có quyền `pages_manage_posts`. Thêm quyền ở Phần 1.2, rồi bấm Vào bằng Facebook lại trên thẻ Nối với Meta.
- **Tin nhắn về mà bình luận không về.** Thiếu quyền bình luận, hoặc ô Bình luận trên Fanpage đang tắt. Thêm quyền ở Phần 1.2 rồi đăng nhập lại, hoặc đổi ô Bình luận trên Fanpage.
- **Bình luận về Naota mà bot không trả lời.** Ô Bình luận trên Fanpage đang chọn "Đưa vào Hộp thư để bạn trả lời". Muốn bot trả lời thì đổi sang "Bot trả lời công khai luôn".
- **Bảng kiểm tra báo webhook đỏ.** Naota chưa khai được webhook. Bấm Tự sửa. Vẫn đỏ thì làm tay theo mục ngay phía trên.
