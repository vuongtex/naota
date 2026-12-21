# Chuyên đề: Làm cạn tài nguyên và làm dừng dịch vụ

## Đọc khi

Repo nhận đầu vào lớn hay phức tạp (file tải lên, JSON, XML, ảnh, nén), dùng regex trên dữ liệu
người dùng, có hàng đợi, tác vụ nền, giới hạn tốc độ, hạn mức (quota), hay gọi dịch vụ trả tiền.

## Luật riêng

- **Không bao giờ** thử làm dừng một dịch vụ thật hay dùng chung. Đo trong hộp cát có giới hạn CPU,
  bộ nhớ, thời gian, với đầu vào nhỏ đủ thấy tỉ lệ khuếch đại.
- Chỉ là lỗi khi người quyền thấp (thường là người lạ hay một khách thuê) làm hại **người khác** hay
  dịch vụ chung, và chi phí của họ nhỏ hơn nhiều so với thiệt hại. Một người làm chậm chính phiên
  của mình không phải lỗi.

## Chỗ hay hỏng

### Khuếch đại tính toán
- Regex có lặp lồng nhau (`(a+)+`, `(.*)*`) chạy trên chuỗi người dùng với bộ máy quay lui.
- Giải nén không giới hạn tỉ lệ (bom nén); XML mở rộng thực thể lồng nhau.
- Ảnh khai kích thước rất lớn trong đầu file nhưng nhỏ khi tải lên; chuyển đổi tài liệu, video tốn
  CPU theo tham số người dùng.
- Băm mật khẩu tốn kém chạy trước khi giới hạn số lần thử; độ dài mật khẩu không giới hạn.
- Truy vấn không phân trang, sắp xếp hay lọc trên cột không có chỉ mục theo yêu cầu người dùng.

- Việc tốn kém chạy **trước khi đăng nhập** hay trước khi kiểm quyền: giải mã, giải nén, kiểm chữ
  ký, đọc cả thân yêu cầu lớn, gọi dịch vụ ngoài. Người lạ gửi một yêu cầu rẻ, máy chủ tốn gấp
  trăm lần.
- Người dùng huỷ yêu cầu hay ngắt kết nối mà việc nền vẫn chạy tiếp tới hết, nên gửi rồi huỷ liên
  tục là chồng chất được việc.

### Tích tụ tài nguyên
- Không giới hạn kích thước thân yêu cầu, số trường, độ sâu lồng nhau.
- Kết nối, luồng, file tạm, bản ghi tạo ra mà không bao giờ dọn; WebSocket không giới hạn số kết nối.
- Bộ đệm không giới hạn kích thước, khoá do người dùng chọn.

### Hạn mức và lập lịch
- Giới hạn tốc độ theo IP lấy từ header máy khách tự đặt; theo tài khoản nhưng tạo tài khoản miễn phí.
- Một khách thuê đầy hàng đợi chung làm khách khác phải chờ; không có hàng đợi hay hạn mức riêng.
- Gọi API trả tiền (mô hình AI, SMS, email) theo yêu cầu người lạ mà không giới hạn, làm chủ mất tiền.

### Lỗi và phục hồi
- Một tin lỗi làm consumer crash rồi được giao lại mãi (tin độc), chặn cả hàng đợi.
- Thử lại không có thời gian chờ tăng dần, làm sập dịch vụ phụ khi nó vừa chậm.
- Ngoại lệ chưa bắt làm sập cả tiến trình phục vụ mọi người thay vì một yêu cầu.

## Trước khi báo lỗi

- Đo tỉ lệ: đầu vào bao nhiêu byte gây bao nhiêu CPU giây hay bao nhiêu bộ nhớ, trong hộp cát.
- Chỉ ra ai bị hại (khách thuê khác, cả dịch vụ, ví tiền của chủ) và vì sao kẻ tấn công không bị
  chặn bởi giới hạn có sẵn.
- Giới hạn có thể nằm ở proxy hay hạ tầng ngoài repo. Không thấy thì ghi `unproven` cho phần đó.
