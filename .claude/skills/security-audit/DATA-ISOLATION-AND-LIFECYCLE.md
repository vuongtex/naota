# Chuyên đề: Tách dữ liệu giữa khách và vòng đời dữ liệu

## Đọc khi

Nhiều người dùng, nhiều shop hay nhiều tổ chức (tenant) dùng chung một hệ thống; có tính năng xuất,
nhập, sao lưu, khôi phục, di chuyển dữ liệu, xoá tài khoản, thu hồi quyền, chia sẻ link.

## Luật riêng

- Chứng minh bằng **hai tài khoản giả ở hai tenant giả**. Không bao giờ dùng dữ liệu thật.
- Hỏi ở mọi nơi dữ liệu đi qua: "nó còn biết nó thuộc về ai không?". Dữ liệu mất nhãn chủ là chỗ
  rò rỉ hay xảy ra.

## Chỗ hay hỏng

### Tách tenant và bản ghi
- Truy vấn quên lọc `tenant_id` ở một đường: trang chi tiết, xuất CSV, tìm kiếm, đếm, gợi ý tự điền,
  API phiên bản cũ.
- Tenant lấy từ tham số do máy khách gửi thay vì từ phiên đăng nhập.
- Khoá bộ đệm, tên file, tên hàng đợi, tên bucket không chứa tenant nên hai tenant đè hay đọc của nhau.
- Tác vụ nền chạy với quyền hệ thống mà nhận id bản ghi từ yêu cầu của người dùng.
- Quan hệ lồng nhau: kiểm quyền với đối tượng cha nhưng nhận id đối tượng con không thuộc cha đó.

### Dữ liệu dẫn xuất
- Chỉ mục tìm kiếm, bảng thống kê, ảnh thu nhỏ, bản tóm tắt, vector nhúng (embedding) không mang
  nhãn tenant, nên lộ qua tìm kiếm hay gợi ý.
- Thông báo, email, webhook gửi nhầm người vì dựng danh sách nhận từ dữ liệu cũ.
- Log, lỗi, bản ghi kiểm toán chứa dữ liệu của tenant khác mà tenant này xem được.

### Xuất, sao lưu, khôi phục, di chuyển
- File xuất để ở đường dẫn công khai, tên đoán được, link không hết hạn.
- Khôi phục từ bản sao lưu nhận luôn trường `tenant_id` hay `owner_id` trong file, nên ghi được vào
  tenant khác.
- Nhập file (CSV, JSON, ZIP) tin id có sẵn trong file; giải nén không kiểm đường dẫn.
- Script di chuyển dữ liệu bỏ qua cột chủ sở hữu, hoặc làm mất cờ riêng tư.

### Xoá, thu hồi, hết hạn
- Xoá tài khoản nhưng còn token, khoá API, link chia sẻ, phiên đăng nhập, bản sao trong bộ đệm.
- Gỡ thành viên khỏi nhóm nhưng quyền vẫn còn trong token đã cấp hay bộ đệm quyền.
- "Xoá mềm" mà các truy vấn khác vẫn trả bản ghi đã xoá.
- Id được dùng lại sau khi xoá, khiến quyền cũ trỏ sang dữ liệu mới của người khác.

## Trước khi báo lỗi

- Ghi rõ tenant A làm gì, dữ liệu nào của tenant B bị đọc hay sửa.
- Một người xem được dữ liệu **của chính tổ chức mình** theo thiết kế thì không phải lỗi. Đọc mô tả
  vai trò trong repo trước khi kết luận.
- Lỗi xoá hay thu hồi cần chỉ ra thời điểm: sau khi thu hồi, hành động nào vẫn làm được.
