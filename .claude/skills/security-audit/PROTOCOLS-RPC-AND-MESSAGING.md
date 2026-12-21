# Chuyên đề: Giao thức, RPC và hàng đợi tin

## Đọc khi

Repo có gRPC, Thrift, GraphQL, WebSocket, JSON-RPC, giao thức nhị phân tự viết, hoặc hàng đợi tin
(Kafka, RabbitMQ, NATS, Redis, SQS, Pub/Sub).

## Luật riêng

- Chạy máy chủ và máy khách cục bộ trong hộp cát, broker cục bộ nếu cần. Không kết nối broker thật.
- Quyền trên broker (ACL) thường nằm ngoài repo. Không thấy thì kết luận phụ thuộc vào nó là
  `unproven`.

## Chỗ hay hỏng

### Khung tin, lược đồ, cách hiểu
- Độ dài khai trong tin được tin luôn: cấp bộ nhớ theo nó, đọc vượt khung, gộp hai tin thành một.
- Hai bên hiểu một tin khác nhau: trường trùng tên, kiểu số khác nhau, trường lạ bị bỏ qua ở bên kiểm
  nhưng được dùng ở bên làm.
- GraphQL: kiểm quyền ở truy vấn gốc nhưng không ở trường lồng nhau; bí danh (alias) và gom lô cho
  phép thử mật khẩu hàng loạt; truy vấn lồng sâu không giới hạn.
- Giải mã tin thành kiểu do tin tự khai (đa hình) dẫn tới giải tuần tự hoá nguy hiểm.

### Danh tính và quyền của RPC
- Gọi giữa các dịch vụ mặc định là tin nhau, nên ai gửi được vào mạng nội bộ là gọi được hàm quản trị.
- Danh tính người dùng chuyển qua metadata hay header mà dịch vụ nhận không kiểm chữ ký.
- Một phương thức mới thêm vào service mà quên gắn bộ chặn (interceptor) kiểm quyền.
- WebSocket kiểm đăng nhập lúc bắt tay nhưng không kiểm quyền với từng kênh hay từng tin sau đó;
  không kiểm `Origin` khi bắt tay (chiếm kết nối từ trang khác).

### Tách hàng đợi
- Tên chủ đề hay hàng đợi ghép từ dữ liệu người dùng, nên đăng ký được vào chủ đề của người khác.
- Consumer tin trường `user_id` trong tin mà ai cũng gửi được vào hàng đợi đó.
- Tin lỗi chuyển sang hàng đợi chết (dead letter) mà ai cũng đọc được.

### Phát lại, thứ tự, giao dịch
- Tin có chữ ký nhưng không có số dùng một lần hay thời hạn, nên phát lại được.
- Xử lý "ít nhất một lần" mà hành động không lặp an toàn (trừ tiền hai lần).
- Tin tới sai thứ tự làm trạng thái quay ngược (huỷ trước, tạo sau).
- Ghi cơ sở dữ liệu và gửi tin không cùng giao dịch, nên một bên thành một bên không.

## Trước khi báo lỗi

- Chỉ ra **ai gửi được** tin hay lời gọi đó trong cấu hình có trong repo. Nếu chỉ dịch vụ nội bộ đã
  xác thực mới gửi được, ghi rõ và đánh giá lại hàng rào.
- Với phát lại và thứ tự: chỉ ra hậu quả nghiệp vụ cụ thể, không chỉ "có thể trùng tin".
