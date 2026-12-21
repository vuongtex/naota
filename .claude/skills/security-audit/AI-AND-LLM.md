# Chuyên đề: Mô hình AI, tác tử và công cụ

## Đọc khi

Repo gọi mô hình ngôn ngữ, cho mô hình dùng công cụ (đọc file, chạy lệnh, gửi tin, gọi API), dùng
MCP, tác tử con, tìm kiếm tài liệu đưa vào ngữ cảnh (RAG), hoặc có bộ nhớ dài hạn cho mô hình.

## Luật riêng

- **Mô hình không phải hàng rào.** Lời dặn trong system prompt ("đừng làm X") không chặn được ai.
  Rào thật là mã: kiểm quyền trước khi chạy công cụ, giới hạn đường dẫn, danh sách cho phép, xin
  người dùng duyệt.
- Kẻ tấn công thường không chat với mô hình mà **viết vào chỗ mô hình sẽ đọc**: trang web, email,
  tài liệu, kết quả công cụ, tin nhắn khách hàng.
- Không thử trên mô hình hay API trả tiền thật. Dùng mô hình giả trả lời theo kịch bản trong test
  cục bộ để chứng minh đường đi từ lời mô hình tới hành động.

## Chỗ hay hỏng

### Ngữ cảnh, tìm kiếm, bộ nhớ
- Nội dung bên ngoài (web, email, file tải lên, kết quả tìm kiếm) được ghép vào lời nhắc ngang hàng
  với lời của chủ, không đánh dấu là dữ liệu.
- Kho tài liệu RAG chung nhiều tenant, nên tìm kiếm trả tài liệu của người khác.
- Bộ nhớ dài hạn ghi được từ nội dung bên ngoài, rồi lần sau được đọc như lời chủ dặn.

### Công cụ và hành động
- Công cụ có tác dụng ra ngoài (gửi tin, thanh toán, xoá, chạy lệnh) chạy theo yêu cầu của mô hình
  mà không kiểm quyền của **người đang dùng** hay không xin duyệt.
- Tham số công cụ do mô hình điền đi thẳng vào shell, SQL, đường dẫn file, URL (chèn lệnh, đi ra
  ngoài thư mục, SSRF).
- Công cụ đọc file không giới hạn thư mục, đọc được khoá, `.env`, file của người dùng khác.
- Chế độ "chỉ đọc" hay "tự động có duyệt" chỉ ghi trong lời nhắc, không ép trong mã.
- Lời gọi công cụ lặp vô hạn hay tốn tiền không giới hạn.

### MCP và tác tử con
- Máy chủ MCP bên thứ ba được tin như mã của mình: mô tả công cụ chứa lời dặn ẩn, kết quả công cụ
  chứa lệnh.
- Tác tử con nhận quyền rộng hơn việc được giao, hay kế thừa token của chủ.
- Token, khoá của dịch vụ được đưa vào ngữ cảnh mô hình, rồi lộ qua câu trả lời hay công cụ.

### Đầu ra
- Câu trả lời của mô hình được hiển thị dạng HTML hay Markdown cho phép ảnh từ URL bất kỳ (lộ dữ liệu
  qua URL ảnh), link `javascript:`.
- Đầu ra của mô hình được chạy như mã, như lệnh, hay ghi đè file cấu hình mà không kiểm.
- Bot trả lời khách đọc được dữ liệu nội bộ không dành cho khách.

## Trước khi báo lỗi

- Vẽ đủ chuỗi: **ai viết nội dung** → nội dung vào ngữ cảnh ở đâu → mô hình gọi công cụ nào → mã
  có chặn không → hành động gì xảy ra với tài nguyên của ai.
- "Mô hình có thể bị lừa nói điều sai" một mình không phải lỗi bảo mật. Lỗi là khi lời mô hình dẫn
  tới hành động hay dữ liệu vượt quyền của người gây ra nó.
- Chứng minh bằng mô hình giả theo kịch bản: nếu mô hình trả lời X thì mã làm Y. Không cần (và không
  nên) chứng minh mô hình thật sẽ trả lời X; ghi phần đó trong `conditions`.
