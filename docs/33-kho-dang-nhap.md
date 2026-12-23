# 33 - Phiên đăng nhập (cookie)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/33-login-vault.md)*

Có những trang chỉ xem được khi đã đăng nhập: kênh người bán Shopee, trang affiliate, trang quản trị web. Trang **Phiên đăng nhập** giúp Naota vào được những trang đó.

Cách làm rất đơn giản. Bạn đăng nhập một lần. Naota cất lại "phiên đăng nhập" đó (gọi là cookie). Lần sau Naota tự dùng lại, không cần bạn gõ mật khẩu. Naota đọc được trang, và còn **bấm nút, điền form** được nữa.

Trang này không bắt buộc. Không cất phiên nào thì Naota vẫn chạy bình thường.

Trang nằm trong nhóm **Nâng cao**, ở menu tài khoản dưới chân thanh bên. Giao diện tiếng Anh gọi trang này là **Saved logins**.

## Cất một phiên đăng nhập

### Cách dễ nhất: đăng nhập ngay trong Naota

1. Bấm **Thêm cookie mới**, rồi bấm **Mở trang Lướt web**.
2. Trang [Lướt web](38-trinh-duyet.md) mở ra. Đây là một trình duyệt chạy ngay trên máy cài Naota.
3. Đăng nhập vào trang web như bạn vẫn làm trên Chrome.
4. Bấm nút **Giữ đăng nhập**. Phiên được cất vào trang Phiên đăng nhập.

Không phải cài thêm tiện ích nào. Nếu Naota chạy trên VPS, trang web thấy đúng địa chỉ IP mà Naota sẽ dùng về sau. Nhờ vậy ít bị hỏi xác minh hơn.

### Cách thứ hai: dán cookie từ trình duyệt của bạn

1. Cài tiện ích **Cookie-Editor** vào Chrome hay Edge.
2. Mở trang bạn đã đăng nhập. Bấm hình Cookie-Editor, chọn **Export**, rồi chọn **JSON**. Cookie được chép sẵn, chỉ việc dán.
3. Trong Naota, mở trang **Phiên đăng nhập**, bấm **Thêm cookie mới**.
4. Đặt một cái tên dễ nhớ, ví dụ "Shopee bán hàng". Dán cookie vào ô **Cookie bạn xuất ra**.
5. Đọc dòng cảnh báo rủi ro ngay trên nút lưu. Rồi bấm **Lưu và thử ngay**.

### Cách thứ ba: dùng file cookie có sẵn

Bạn có thể đã có file cookie: file JSON do Cookie-Editor xuất, hoặc file `cookies.txt` từ tiện ích Get cookies.txt LOCALLY. Có ba cách đưa file vào:

- bấm **Đưa file lên** ở đầu trang;
- bấm **Lấy file** trong form;
- hoặc kéo thả file vào ô dán.

Naota đọc file ngay trên trình duyệt. Nếu ô **Tên gọi** còn trống, Naota lấy tên file làm tên. File lớn nhất 1 MB.

Naota cũng nhận chữ trong file `cookies.txt` và chuỗi dạng `tên=giá trị; ...`. Với chuỗi này, bạn điền thêm ô **Địa chỉ web**, ví dụ `shopee.vn`.

## Mỗi thẻ cho bạn biết gì

Mỗi phiên đã cất là một thẻ. Trên thẻ có:

- **Vẫn đăng nhập**: lần kiểm gần nhất, trang mở ra mà không bị đẩy về màn hình đăng nhập.
- **Hết hạn rồi**: trang đẩy về màn hình đăng nhập, hoặc báo lỗi 401, 403.
- **Trang không tải được**: không mở được trang (mất mạng, trang sập). Chưa chắc là phiên đã hết hạn.
- **Dùng tới** hoặc **N ngày nữa hết**: tính theo ngày hết hạn ghi trong cookie.
- Công tắc **Cho Naota dùng**: tắt đi thì AI và các mục theo dõi trang thôi dùng phiên này. Cookie vẫn được giữ.
- Công tắc **Cho Naota bấm nút, điền form**: bật thì Naota được thao tác thật bằng phiên này trong trình duyệt. Tắt thì Naota chỉ đọc.
- **Đang có trong trình duyệt của Naota**: phiên này đang nằm trong trình duyệt mà Naota điều khiển.

Các nút trên thẻ:

- **Kiểm xem**: mở trang kiểm tra bằng phiên đó. Mặc định là trang chủ của tên miền. Muốn kết quả đúng hơn, vào nút ba chấm, chọn **Trang để kiểm**, rồi đặt một trang chỉ xem được khi đã đăng nhập (ví dụ trang đơn hàng).
- **Làm mới**: dán cookie mới khi phiên cũ hết hạn.
- **Mở trang Lướt web để đăng nhập lại**: Naota xoá cookie cũ và mở trang kiểm tra ở trang Lướt web. Bạn đăng nhập lại, bấm **Giữ đăng nhập**, thế là thẻ được cập nhật.

## Naota dùng phiên đăng nhập để làm gì

**1. Đọc trang khi bạn nhờ trong chat.** Bộ não nào cũng có tool `naota_login`. Bạn nói "xem giúp anh trang đơn hàng Shopee" kèm link. Naota mở trang bằng phiên đã cất và đọc nội dung. Phiên hết hạn thì Naota nói thẳng và nhờ bạn cập nhật, không thử đi thử lại.

**2. Theo dõi trang cần đăng nhập.** Một mục theo dõi trang có thể gắn một phiên đăng nhập (trường `login_id` của `POST /watch`). Có hai cách gắn:

- Trên trang **Việc cần làm**, tab **Việc của Naota**, mục **Việc lặp**, bấm **Theo dõi trang web**. Chọn tài khoản ở ô **Đăng nhập (khi trang cần)**. Ô này chỉ hiện khi có ít nhất một phiên đang bật **Cho Naota dùng**, và chỉ liệt kê những phiên đó.
- Hoặc nói trong chat, kèm tên phiên. Tool `naota_watch` nhận `login`, là tên hoặc mã của phiên.

Mục theo dõi có gắn phiên vẫn hiện ở mục **Việc lặp** như mọi mục khác. Phiên hết hạn thì mục đó tự tạm dừng và báo bạn một lần.

**3. Bấm nút và điền form.** Ví dụ: "vào kênh người bán Shopee, điền form trả lời đánh giá này giúp anh". Naota nạp phiên vào trình duyệt, mở trang, rồi thao tác như một người thật.

Hai việc đầu chỉ tải trang về và lấy chữ. Trang dựng hoàn toàn bằng JavaScript có thể ra rất ít chữ. Khi cần bấm, cần gõ, hoặc trang dùng nhiều JavaScript, Naota chuyển sang dùng trình duyệt.

## Muốn Naota bấm và điền form

Cần đủ ba điều:

1. **Đã nối Playwright** ở trang **Kết nối dữ liệu**. Playwright là trình duyệt mà Naota điều khiển. Chưa nối thì Naota nói thẳng là đang thiếu.
2. Công tắc **Cho Naota bấm nút, điền form** trên thẻ đang bật. Phiên mới cất thì bật sẵn. Phiên cất từ các bản cũ thì **tắt sẵn**, vì lúc đó Naota mới chỉ biết đọc. Khi bạn bật lên, Naota hỏi lại bạn một lần cho chắc.
3. Lượt chạy ở mức **Toàn quyền**. Việc nền chạy ở mức nhẹ hơn (chỉ đọc, chỉ viết nháp) thì không được mở trình duyệt đã đăng nhập.

Naota đưa cookie thẳng vào trình duyệt qua kết nối Playwright. Không có file cookie nào được ghi ra đĩa. Cũng không phải khởi động lại kết nối.

Những việc Naota tự lo cho bạn:

- **Giữ phiên mới nhất.** Nhiều trang tự đổi cookie trong lúc bạn dùng. Lần mở sau, Naota chỉ thêm những cookie còn thiếu. Nó không lấy bản cũ đè lên bản mới trong trình duyệt. Mỗi lần vào trang thành công, bản mới được cất ngược về (vẫn mã hoá). Nhờ vậy việc đọc trang và theo dõi trang cũng dùng được phiên mới.
- **Khi bạn bấm Làm mới và dán cookie mới**, lần mở kế tiếp sẽ thay hẳn bản đang có trong trình duyệt.
- **Hai tài khoản trên cùng một trang** (ví dụ hai shop Shopee): trình duyệt mỗi lúc chỉ giữ được một tài khoản. Bạn gọi tài khoản nào, Naota chuyển sang tài khoản đó.
- **Khi bạn tắt công tắc hoặc bấm Xoá đi**, Naota gỡ phiên đó khỏi trình duyệt. Gỡ không được thì Naota báo ngay, để bạn tự đăng xuất trên trang web.

## Giữ an toàn

- Cookie được **mã hoá** trên máy chủ. Máy chưa mã hoá được (thiếu thư viện `cryptography`) thì Naota không lưu, chứ không ghi cookie ra đĩa ở dạng đọc được.
- **AI không bao giờ thấy giá trị cookie.** Tool của Naota chỉ trả về nội dung trang và tên phiên, kể cả khi trình duyệt báo lỗi.
- Cookie chỉ được gửi tới đúng tên miền của nó. Naota kiểm lại ở **mỗi lần trang chuyển hướng**. Trang chuyển sang site khác thì cookie không đi theo.
- Muốn mở trang Phiên đăng nhập phải **đăng nhập dashboard thật**. API token không đọc hay thêm phiên được.
- **Chatbot trả lời khách không có tool này.** Thêm nữa, khi trình duyệt đã từng giữ một phiên của bạn, chatbot trả lời khách **thôi dùng kết nối trình duyệt đó**. Như vậy người lạ không thể lướt web bằng tài khoản của bạn.

## Những điều bạn cần biết rõ

- Cookie là chìa khoá vào tài khoản, mở được mà không cần mật khẩu. Đừng dán cookie của người khác. Đừng gửi cookie cho ai.
- **Rủi ro do bạn tự chịu.** Khi được bấm và điền form, Naota làm việc thật bằng tài khoản của bạn: gửi form, đăng bài, đặt hàng, đổi cài đặt. Đã làm là không quay lại được. Tốt nhất dùng một tài khoản riêng cho Naota, đừng dùng tài khoản chính.
- Một trang web có thể chứa chữ cố tình xúi AI làm việc ngoài ý bạn. Naota coi nội dung trang là dữ liệu, không phải lệnh. Nhưng không có lớp chặn nào an toàn tuyệt đối.
- Khi điều khiển trình duyệt đã đăng nhập, AI thấy mọi thứ trong phiên đó, giống một người đang ngồi trước máy của bạn.
- Trang web có thể đòi xác minh, thậm chí khoá tài khoản, khi thấy có máy tự điều khiển. Nhiều nơi cấm việc này trong điều khoản sử dụng.
- Facebook và Google hay đòi xác minh khi phiên được dùng từ một IP khác lúc đăng nhập (ví dụ Naota chạy trên VPS). Các trang nhỏ thường dễ tính hơn.
- Phiên nào rồi cũng hết hạn. Lúc đó bấm **Mở trang Lướt web để đăng nhập lại** trên thẻ. Hoặc đăng nhập lại trên trình duyệt của bạn, xuất cookie, rồi bấm **Làm mới**.
- Trang nào có API hay MCP chính thức (Facebook Ads, Gmail, Lịch) thì nên đi đường đó. Đường đó bền và an toàn hơn cookie.

## Dành cho người viết code

- Kho ở `server/login_vault.py`, đọc cookie ở `login_cookies.py`, mở trang và công cụ ở `login_desk.py`, nối vào app ở `login_wiring.py`. Dữ liệu nằm trong `login_vault.sqlite3` ở thư mục dữ liệu (quyền 600). Route là `/logins` và `/logins/action`. Giao diện ở `dashboard/logins.js`.
- Tool `naota_login` thuộc plugin `naota-login`. Hai lệnh `list` và `fetch` ở mức `readonly`, lệnh `browser` ở mức `full`. Tool nằm trong `OWNER_ONLY_TOOLS`.
- Bảng theo dõi trang có thêm cột `login_id`.
- Phần trình duyệt ở `server/browser_login.py`. Nó nạp, đọc và xoá cookie qua tool chạy mã của kết nối Playwright (`browser_run_code_unsafe`). Kho có thêm hai cột `allow_act` và `browser_at`. Hàm `mcp_hub.discover_all` bỏ kết nối trình duyệt ra khỏi danh sách tool của chatbot khách.
