# Chuyên đề: An toàn bộ nhớ, file nhị phân và nhân hệ điều hành

## Đọc khi

Repo có C, C++, Rust có `unsafe`, Go có `unsafe` hay cgo, gọi thư viện gốc qua FFI, trình đọc định
dạng nhị phân (ảnh, âm thanh, nén, tài liệu), trình nạp plugin, mô-đun nhân, driver.

## Luật riêng

- Bằng chứng tốt nhất là **công cụ kiểm bộ nhớ** (AddressSanitizer, UndefinedBehaviorSanitizer,
  Valgrind, Miri) báo lỗi trên một đầu vào nhỏ, chạy trong hộp cát.
- Một lần crash chưa phải lỗ hổng. Cần chỉ ra: đầu vào do ai đưa, chạy trong tiến trình của ai, và
  hậu quả (đọc dữ liệu ngoài vùng, ghi đè, làm sập dịch vụ chung).
- Không viết chuỗi khai thác điều khiển luồng chạy (ROP, shellcode). Dừng ở báo cáo của công cụ kiểm.
- Không nạp mô-đun nhân trên máy thật; chỉ dùng máy ảo dùng một lần.

## Chỗ hay hỏng

### Giới hạn, số nguyên, biểu diễn
- Độ dài từ dữ liệu vào dùng để cấp bộ nhớ hay sao chép mà không kiểm trên dưới; phép nhân kích
  thước tràn số rồi cấp vùng nhỏ.
- Chuyển giữa có dấu và không dấu, giữa 64 bit và 32 bit làm số âm thành số rất lớn.
- Lệch một (`<=` thay `<`), thiếu ký tự kết thúc chuỗi, `strcpy`, `sprintf`, `gets`.
- Đọc định dạng: offset trong file trỏ ra ngoài vùng đã đọc; bảng lồng nhau đệ quy không giới hạn.

### Vòng đời, kiểu, đồng thời
- Dùng sau khi giải phóng, giải phóng hai lần, con trỏ treo sau khi vector đổi cỡ.
- Ép kiểu sai giữa các cấu trúc (type confusion); `union` đọc sai thành viên.
- Rust `unsafe`: tạo tham chiếu tới bộ nhớ chưa khởi tạo, vi phạm luật mượn, `Send`/`Sync` khai sai.
- Chạy đua dữ liệu giữa luồng không khoá; kiểm rồi mới dùng (TOCTOU) trên dữ liệu dùng chung.

### FFI và giao diện nhị phân
- Độ dài bộ đệm truyền qua FFI không khớp; ai giải phóng bộ nhớ không rõ.
- Chuỗi từ ngôn ngữ cấp cao chứa byte 0 bị cắt khi sang C, làm lệch kiểm tra.
- Gọi lại (callback) từ mã gốc khi đối tượng phía trên đã bị thu gom.
- Ngoại lệ hay panic chạy xuyên qua ranh giới FFI (C++ ném qua C, Rust panic qua `extern "C"`):
  hành vi không xác định, khoá hay bộ nhớ bỏ dở ở trạng thái hỏng.
- Bộ đệm hay struct truyền sang phía bên kia mà chưa khởi tạo hết, làm lộ byte cũ trong bộ nhớ.

### JIT và mã sinh lúc chạy
- Trình biên dịch JIT, bộ dịch regex hay bytecode tự viết: kiểm biên ở trình thông dịch nhưng mã
  máy sinh ra bỏ qua, hoặc ngược lại; hai đường cho kết quả khác nhau với cùng dữ liệu.
- Vùng nhớ vừa ghi được vừa chạy được; mã sinh từ dữ liệu người dùng mà không kiểm lại sau tối ưu.

### Nạp file nhị phân và thời gian chạy
- Nạp plugin, thư viện động theo đường dẫn người dùng ghi được.
- `dlopen` hay `LoadLibrary` với tên tương đối; biến môi trường `LD_PRELOAD`, `PATH` do bên ngoài đặt.
- Bỏ các cờ bảo vệ lúc biên dịch (ngăn xếp không thực thi, ASLR) chỉ là lỗi khi đi kèm một lỗi bộ
  nhớ thật.

### Nhân và giao diện quyền cao
- `ioctl` nhận con trỏ từ người dùng mà không dùng hàm sao chép an toàn; thiếu kiểm quyền gọi.
- Đọc giá trị từ bộ nhớ người dùng hai lần (double fetch) trong khi người dùng đổi được giữa hai lần.
- Lộ địa chỉ nhân hay dữ liệu chưa xoá ra người dùng.

## Trước khi báo lỗi

- Đính kèm (trong `artifacts/`) báo cáo của công cụ kiểm và đầu vào nhỏ nhất gây lỗi.
- Ghi rõ ai cung cấp đầu vào. Chương trình chỉ đọc file do chính người dùng tạo cho chính mình thì
  thường không có rào để vượt.
- Mức nặng nhẹ dựa trên hiệu ứng đã thấy. "Có thể dẫn tới chạy mã" mà chưa thấy ghi đè có điều khiển
  thì không chấm `critical`.
