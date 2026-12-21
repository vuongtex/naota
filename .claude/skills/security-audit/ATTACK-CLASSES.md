# Các họ tấn công chung

File này dùng ở bước 1 (đặt tên phần `attack` của ô trong sổ phủ) và bước 2 (người săn biết cần
nhìn gì). Tên in đậm trong ngoặc là slug dùng trong sổ phủ. Chuyên đề nào có họ riêng thì file
chuyên đề nói thêm, nhưng vẫn dùng một trong các slug dưới đây hoặc một slug mới ghi rõ trong `map.md`.

Với mỗi họ: **Tìm ở đâu**, **Dấu hiệu**, **Bằng chứng tối thiểu** để thành nghi vấn.

## Danh tính và quyền

### Vượt đăng nhập (`authn-bypass`)
- Tìm ở đâu: middleware đăng nhập, danh sách route "công khai", chỗ đọc token hay cookie.
- Dấu hiệu: route mới không nằm sau middleware; so khớp đường dẫn bằng tiền tố hoặc regex lỏng
  (`/admin` khác `/admin/`, chữ hoa, `%2e`); token hết hạn hay chữ ký không được kiểm; JWT chấp nhận
  `alg: none` hay đổi thuật toán; khoá kiểm chữ ký chọn theo `kid`, `jku`, `x5u` lấy từ chính token;
  đọc token mà không kiểm chữ ký; không kiểm `aud`, nên token cấp cho dịch vụ khác vẫn qua; nhánh
  lỗi trả "cho qua".
- Bằng chứng: một request không có danh tính hợp lệ chạm tới hành động cần đăng nhập.

### Đụng bản ghi của người khác (`object-access`)
- Tìm ở đâu: mọi chỗ lấy bản ghi theo id do người gọi đưa (URL, body, tên file, khoá bộ đệm).
- Dấu hiệu: truy vấn chỉ lọc theo id, không lọc theo chủ hay tenant; kiểm quyền ở trang danh sách
  nhưng quên ở trang chi tiết, xuất file, xoá, sửa; thao tác hàng loạt (bulk, batch, nhập, xuất)
  chỉ kiểm phần tử đầu hoặc không kiểm từng phần tử; chỉ kiểm "đã đăng nhập" mà không kiểm "có
  được phép với bản ghi này"; id tuần tự hoặc đoán được.
- Bằng chứng: tài khoản giả A đọc hoặc sửa được bản ghi giả của B.

### Leo quyền (`privilege`)
- Tìm ở đâu: kiểm vai trò, API quản trị, chỗ cập nhật hồ sơ, mời thành viên.
- Dấu hiệu: gán hàng loạt trường từ body (`role`, `is_admin`, `owner_id` lọt vào); kiểm vai trò ở
  giao diện mà API không kiểm; quyền lưu trong token do máy khách tự sửa được.
- Bằng chứng: người quyền thấp làm được một việc chỉ người quyền cao được làm.

## Dữ liệu điều khiển được đi vào chỗ nguy hiểm

### Chèn lệnh, chèn truy vấn (`injection`)
- Tìm ở đâu: SQL ghép chuỗi, truy vấn NoSQL nhận object từ người dùng, `subprocess` với
  `shell=True`, `exec`, template dựng từ chuỗi người dùng, truy vấn LDAP, XPath, header và log ghép
  chuỗi. Nhớ cả tên trường, tên cột, khoá sắp xếp do người dùng chọn, không chỉ giá trị.
- Dấu hiệu: f-string hay `+` dựng câu lệnh; tham số không qua placeholder; danh sách cho phép thiếu.
- Bằng chứng: một dữ liệu vào làm đổi **cấu trúc** câu lệnh (thêm điều kiện, thêm lệnh), thấy
  được trong test cục bộ hoặc chắc chắn từ mã.

### Script chạy ở máy người khác (`xss`)
- Tìm ở đâu: `innerHTML`, `dangerouslySetInnerHTML`, `v-html`, template tắt tự thoát ký tự, Markdown
  cho phép HTML, thuộc tính `href` nhận `javascript:`, SVG tải lên.
- Dấu hiệu: dữ liệu của người A hiện ra ở trang của người B mà không qua thoát ký tự đúng ngữ cảnh.
- Bằng chứng: chuỗi đánh dấu vô hại (ví dụ thẻ có id riêng) xuất hiện dưới dạng phần tử thật trong
  DOM của trang khác người.

### Đường dẫn và file (`path-file`)
- Tìm ở đâu: ghép đường dẫn với tên do người dùng đưa, giải nén, tải lên, đọc file theo tham số.
- Dấu hiệu: `..`, đường dẫn tuyệt đối, liên kết tượng trưng, tên file Windows đặc biệt; giải nén
  không kiểm đường dẫn từng mục (zip slip); kiểm đuôi file thay vì nội dung; file tải lên được phục
  vụ lại với kiểu nội dung chạy được.
- Bằng chứng: đọc hay ghi được file giả nằm ngoài thư mục cho phép, trong hộp cát.

### Yêu cầu mạng bị điều khiển (`ssrf`)
- Tìm ở đâu: tải ảnh từ URL, webhook, xem trước link, nhập dữ liệu từ URL, proxy.
- Dấu hiệu: không chặn địa chỉ nội bộ (127.0.0.1, 169.254.169.254, mạng riêng, IPv6, tên miền trỏ
  về nội bộ); chỉ kiểm trước khi theo chuyển hướng; kiểm tên rồi phân giải lại (DNS rebinding); IP viết kiểu lạ (thập phân, bát phân, `0x`, IPv4 lồng
  trong IPv6); bộ kiểm URL và thư viện gửi yêu cầu hiểu cùng một URL khác nhau (`@`, `\`, `#`).
- Bằng chứng: trong test cục bộ, hàm gửi yêu cầu tới một máy chủ giả trên 127.0.0.1 mà luật đáng
  lẽ phải chặn. Không bao giờ thử gọi địa chỉ siêu dữ liệu của mây thật.

### Giải tuần tự hoá không an toàn (`deserialization`)
- Tìm ở đâu: `pickle`, PyYAML với `Loader`, `UnsafeLoader`, `unsafe_load` (hoặc `FullLoader` trước bản 5.4), `marshal`, Java `ObjectInputStream`,
  `BinaryFormatter`, PHP `unserialize`, đối tượng lấy kiểu từ dữ liệu.
- Bằng chứng: dữ liệu do người ngoài đưa tới được hàm giải mã đó (chứng minh đường đi là đủ, không
  cần dựng chuỗi khai thác).

## Bí mật, mật mã, trạng thái

### Bí mật và mật mã (`crypto-secrets`)
- Dấu hiệu: khoá hay mật khẩu viết cứng; so sánh token bằng `==` thay vì so sánh đều thời gian;
  số ngẫu nhiên không dùng nguồn an toàn cho token; băm mật khẩu bằng hàm băm nhanh (MD5, SHA1,
  SHA-256, có muối cũng vậy) thay vì hàm chậm như Argon2id, scrypt, bcrypt; IV hay nonce lặp lại;
  chế độ ECB; mã hoá mà không kiểm toàn vẹn (không MAC, không AEAD); lỗi mật mã thì rơi về bản rõ;
  bỏ kiểm chứng chỉ TLS.
- Bằng chứng: chỉ ra ai lấy được gì nhờ điểm yếu đó, không chỉ "thuật toán cũ".

### Chạy đua và trạng thái (`state-race`)
- Dấu hiệu: kiểm rồi mới làm ở hai bước tách rời (TOCTOU); trừ tiền, dùng mã giảm giá, mời thành
  viên không khoá hay không có ràng buộc duy nhất; khoá chống gửi lặp (idempotency) thiếu.
- Bằng chứng: test cục bộ gửi hai yêu cầu song song và thấy kết quả vượt giới hạn.

### Luồng nghiệp vụ (`logic`)
- Dấu hiệu: bỏ qua được một bước (thanh toán, xác minh email); số âm, số rất lớn, đơn vị tiền lệch;
  trạng thái quay ngược được; giá lấy từ máy khách.
- Bằng chứng: một chuỗi thao tác hợp lệ từng bước nhưng kết quả cuối sai luật nghiệp vụ.

## Trình duyệt và thông tin

### Chuyển hướng và giả yêu cầu (`redirect-csrf`)
- Dấu hiệu: tham số `next`, `redirect_uri` không giới hạn đích; hành động đổi dữ liệu qua `GET`;
  cookie phiên ghi `SameSite=None` (hoặc không ghi, rồi xem mặc định thật của trình duyệt đích) và không
  có token chống CSRF; tên miền con do người khác kiểm soát vẫn là "cùng site", `SameSite` không chặn
  họ; CORS phản chiếu mọi origin kèm cookie. Route chỉ nhận token bearer gửi tay (không phải cookie
  trình duyệt tự gửi) thì không phải CSRF.
- Bằng chứng: trang lạ khiến trình duyệt của nạn nhân làm được một hành động, hoặc đưa token tới
  đích lạ.

### Lộ thông tin (`info-leak`)
- Dấu hiệu: trang lỗi in stack trace hay câu SQL; log ghi token, mật khẩu; API trả nhiều trường hơn
  giao diện cần; thông báo khác nhau giúp dò tài khoản có tồn tại.
- Bằng chứng: chỉ ra thông tin lộ giúp vượt rào nào. Lộ thứ không bí mật thường chỉ là `low`.

### Cấu hình (`config`)
- Dấu hiệu: chế độ debug bật mặc định; khoá mặc định; cổng quản trị mở ra mọi địa chỉ; quyền file
  quá rộng.
- Bằng chứng: cấu hình đó **có trong repo** và được dùng thật. Cấu hình ngoài repo thì `unproven`.

### Lỗi bậc hai và lỗi ghép (`chain`)
- Dấu hiệu: dữ liệu được lưu an toàn ở bước này rồi dùng nguy hiểm ở bước sau (tên hiển thị lưu đúng
  nhưng ghép vào câu SQL của báo cáo, vào email, vào log quản trị); thành phần A tưởng B đã kiểm,
  B tưởng A đã kiểm; hai lỗi nhỏ ghép lại thành một lần vượt rào.
- Tìm thêm: API mà giao diện không gọi tới, tham số hay route không có trong tài liệu, bản sửa lỗi cũ
  bị hoàn tác trong lịch sử git, chú thích `TODO`/`FIXME` cạnh chỗ kiểm quyền, route `/debug`,
  `/env`, `/metrics`, tài khoản mẫu hay mật khẩu seed còn dùng được.
- Bằng chứng: chỉ ra đủ từng mắt xích trong mã; thiếu một mắt xích thì `unproven`.

### Làm cạn tài nguyên (`resource`)
Xem [RESOURCE-EXHAUSTION-AND-AVAILABILITY.md](RESOURCE-EXHAUSTION-AND-AVAILABILITY.md). Chỉ là lỗi
khi người quyền thấp làm hại được người khác hay dịch vụ chung, với chi phí nhỏ so với thiệt hại.
