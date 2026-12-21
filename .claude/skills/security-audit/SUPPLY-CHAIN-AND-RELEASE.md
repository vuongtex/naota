# Chuyên đề: Phụ thuộc, CI và phát hành

## Đọc khi

Repo có file khoá phụ thuộc (`package-lock.json`, `poetry.lock`, `go.sum`...), workflow CI
(GitHub Actions, GitLab CI...), script đóng gói, ký bản phát hành, hoặc cơ chế tự cập nhật.

## Luật riêng

- Không chạy workflow CI thật, không đẩy nhánh, không tạo bản phát hành, không tải gói mới về.
- Lỗ hổng đã biết của một thư viện (CVE) chỉ là lỗi của repo này khi **đường gọi tới phần lỗi có
  thật** trong mã. Chỉ có phiên bản cũ thì không ghi thành lỗi; nhắc trong báo cáo ở phần nên gia cố.

## Chỗ hay hỏng

### Phụ thuộc và đầu vào lúc build
- Không có file khoá, hay khoá nhưng lệnh cài không dùng khoá (`npm install` thay `npm ci`).
- Tên gói nội bộ cũng có trên kho công khai (nhầm lẫn phụ thuộc); kho gói phụ cấu hình ưu tiên sai.
- Script cài đặt (`postinstall`, `setup.py`) chạy mã lạ lúc build.
- Tải file qua HTTP hay không kiểm mã băm; `curl | bash` trong Dockerfile hay CI.

### CI và tự động hoá
- Workflow chạy với mã từ fork (`pull_request_target`, `workflow_run`) mà vẫn có secret hay token
  ghi.
- Chèn lệnh qua tiêu đề PR, tên nhánh, nội dung issue đưa thẳng vào `run:` bằng `${{ }}`.
- Token CI có quyền ghi kho, ghi gói, ghi bản phát hành khi việc chỉ cần đọc.
- Action bên thứ ba ghim theo nhãn (`@v3`) thay vì mã commit; runner tự host dùng chung giữa các kho.
- Bộ đệm CI dùng chung giữa nhánh tin cậy và PR lạ, nên PR đầu độc được bộ đệm của nhánh chính.

### Plugin và tiện ích mở rộng
- Ứng dụng nạp plugin, tiện ích, theme, skill từ kho ngoài mà không kiểm chữ ký hay nguồn; plugin
  chạy chung quyền với ứng dụng chính, đọc được token và file của người dùng.
- Cập nhật plugin tự động thay mã đã duyệt bằng mã mới chưa ai xem; trang quản lý cài được plugin
  qua link mà không hỏi chủ.
- Tiện ích trình duyệt xin quyền rộng (`<all_urls>`, `tabs`, `cookies`) hơn việc cần, hay nhận tin
  từ mọi trang web.

### Phát hành và cập nhật
- Bản phát hành không ký, hay chữ ký không được kiểm ở phía cài đặt.
- Trình tự cập nhật tải qua kênh không mã hoá, không kiểm chữ ký, hay cho hạ phiên bản về bản lỗi.
- Ai có quyền đẩy thẻ (tag) là phát hành được, không cần duyệt.
- Thứ được phát hành không phải thứ đã build và kiểm: bước phát hành build lại, tải lại phụ thuộc,
  hay lấy file từ chỗ ai cũng ghi được, thay vì dùng đúng bản đã kiểm (so mã băm).
- Gói phát hành chứa file không nên có: `.env`, khoá, bản đồ mã nguồn của mã riêng.

## Trước khi báo lỗi

- Chỉ ra **ai** (người lạ mở PR, người đóng góp, người có quyền ghi kho) làm được gì nhờ điểm yếu, và
  ai bị hại (người dùng cài bản phát hành, secret của tổ chức).
- Với workflow: trích đúng sự kiện kích hoạt, quyền của token, và bước dùng dữ liệu không tin cậy.
