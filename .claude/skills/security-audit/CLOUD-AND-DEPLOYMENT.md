# Chuyên đề: Mây, container và triển khai

## Đọc khi

Repo có Terraform, CloudFormation, Pulumi, Helm, manifest Kubernetes, Dockerfile, docker-compose,
cấu hình serverless, chính sách IAM, hay script triển khai.

## Luật riêng

- Chỉ đọc cấu hình và dựng ra bản cục bộ (ví dụ `terraform plan` không có thông tin đăng nhập,
  `helm template`, `docker build` trong hộp cát). **Không** gọi API của nhà cung cấp mây, không đăng
  nhập tài khoản mây, không dò tài nguyên thật.
- Cấu hình trong repo có thể khác cấu hình đang chạy. Ghi rõ kết luận dựa trên file nào; phần chỉ có
  trên giao diện mây thì `unproven`.

## Chỗ hay hỏng

### Danh tính máy và IAM
- Chính sách cho `*` hành động hay `*` tài nguyên; vai trò của dịch vụ web có quyền quản trị.
- Quan hệ tin cậy (trust policy) cho mọi tài khoản hay mọi kho mã CI nhận vai trò.
- Danh tính liên kết từ CI (OIDC) không giới hạn nhánh, kho, môi trường.
- Ứng dụng gọi được địa chỉ siêu dữ liệu của máy (IMDS) mà không bắt buộc bản có token, kết hợp với
  SSRF thành lấy được khoá tạm.

### Mạng và cổng quản trị
- Nhóm bảo mật hay tường lửa mở `0.0.0.0/0` cho cơ sở dữ liệu, Redis, cổng quản trị, SSH.
- Dịch vụ nội bộ có địa chỉ công khai; bảng điều khiển (dashboard) không đăng nhập.
- Ingress chuyển mọi đường dẫn vào dịch vụ quản trị; thiếu luật chặn theo đường dẫn.

### Container và điều phối
- Container chạy bằng root, `privileged`, gắn `docker.sock`, gắn thư mục của máy chủ, dùng mạng máy
  chủ, thêm năng lực (capabilities) không cần.
- Tài khoản dịch vụ Kubernetes gắn sẵn token mà pod không cần; RBAC cho phép đọc secret toàn cụm.
- Ảnh gốc không ghim phiên bản (`latest`), tải script từ mạng lúc build.

### Cấu hình và bí mật
- Khoá, mật khẩu trong file cấu hình, biến môi trường viết cứng, lớp ảnh Docker, lịch sử git.
- Secret được in ra log lúc khởi động hay lúc lỗi.
- Giá trị mặc định nguy hiểm khi biến môi trường thiếu (tắt xác thực, bật debug).

### Kho lưu trữ, sự kiện, biên
- Bucket đọc hay ghi công khai; link ký sẵn (presigned) quá lâu hay cho phép ghi đè.
- Hàm serverless kích hoạt từ sự kiện mà ai cũng tạo được (tải file vào bucket công khai).
- Luật CDN hay edge bỏ qua xác thực cho một số đường dẫn hay phương thức.

## Trước khi báo lỗi

- Ghi rõ file cấu hình, tài nguyên, và **ai từ đâu** lợi dụng được. Cổng mở trong mạng nội bộ đã
  cách ly khác cổng mở ra internet.
- Quyền rộng một mình chưa phải lỗi: chỉ nhắc ở phần nên gia cố, trừ khi chỉ ra đường để kẻ quyền
  thấp dùng được quyền đó.
