# 32 - Canh một trang web mà không tốn token

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/32-page-watch.md)*

Naota có thể canh một trang web theo giờ đã hẹn mà **không tốn token**. Mỗi lượt canh, Naota chỉ tải trang về rồi so chữ với lần trước. Không có AI nào được gọi. Thấy có gì mới thì Naota báo vào khung chat và hòm thư.

Tính năng này hợp với việc chỉ cần ngồi canh một trang. Ví dụ: giá của đối thủ, offer mới trên WarriorPlus, trang chính sách quảng cáo, hàng đã về chưa. Trước đây muốn làm vậy phải dựng loop, mà loop chạy vòng nào là tốn một lượt gọi AI vòng đó.

Có ba kiểu báo:

| Kiểu báo | Naota báo khi nào |
|---|---|
| **Trang có gì khác** | Trang có dòng mới, có dòng bị đổi số (giá, tồn kho), hoặc có dòng bị xoá |
| **Có cụm chữ cần tìm** | Một cụm chữ như "Còn hàng" hiện ra. Chỉ báo một lần lúc nó mới hiện, nó còn nằm đó thì không báo lại |
| **Giá xuống dưới mức** | Trang có giá thấp hơn mức bạn đặt. Ví dụ ngưỡng "1 triệu" thì báo khi thấy giá dưới 1.000.000đ |

## Nhờ Naota trong chat

Cứ nói bình thường, kèm link trang. Ví dụ: "canh giúp anh trang này, giá áo xuống dưới 900k thì báo". Naota dùng tool `naota_watch` để tạo mục theo dõi, rồi báo lại mã của mục đó. Engine nào cũng làm được.

## Xem và quản lý trên trang Việc cần làm

Ngoài cách nhờ trong chat, bạn tạo được mục theo dõi ngay trên trang này. Ở mục **Việc lặp** của tab **Việc của Naota**, bấm nút **Theo dõi trang web**. Một hộp hiện ra: dán địa chỉ trang, chọn kiểu báo, đặt tên và số phút giữa hai lượt canh (từ 5 phút tới 7 ngày, mặc định 60 phút). Trang cần đăng nhập thì chọn tài khoản ở ô **Đăng nhập (khi trang cần)**; ô này chỉ hiện khi [Kho đăng nhập](33-kho-dang-nhap.md) có tài khoản cho Naota dùng. Bấm **Bắt đầu theo dõi** là xong. Chưa tới 30 giây sau khi tạo là lượt canh đầu tiên chạy.

1. Mở nhóm **Công việc** → **Việc cần làm**, tab **Việc của Naota**, mục **Việc lặp**.
2. Mỗi mục theo dõi là một dòng, bấm vào tên sẽ thấy **Kiểu** là **Canh trang web**.
3. Trên dòng đó có **Chạy ngay** để canh liền không đợi tới giờ, **Tạm dừng** / **Cho chạy tiếp**, và **Xoá**.

Lượt canh nào lỗi liên tục thì mục đó hiện thêm ở mục **Chạy bị lỗi**, kèm lý do.

## Các kiểu viết giá Naota hiểu

`1.250.000đ`, `990.000 ₫`, `2.000.000 VND`, `4.500.000 đồng`, `1,25 triệu`, `1tr2`, `250k`, `99K`, `$12.99`, `1,299.00 USD`.

Ngưỡng bạn viết kiểu nào cũng được. Có một điều cần nhớ: ngưỡng tính bằng đồng thì chỉ so với giá bằng đồng, ngưỡng tính bằng đô thì chỉ so với giá bằng đô.

## Naota tránh báo vớ vẩn thế nào

- **Chữ chỉ giờ tự đổi thì không tính.** Ví dụ "3 phút trước", "1 giờ trước", "hôm qua", "vừa xong", "posted 2 hours ago".
- **Dòng chỉ đổi con số được ghi là "Cập nhật"**, để riêng với "Mới" và "Đã xoá". Nhìn vào là biết giá nào vừa đổi.
- **Mỗi lần báo có một khoá riêng.** Máy chủ có khởi động lại thì cũng không báo hai lần.
- **Với kiểu "Trang có gì khác", lượt đầu chỉ ghi lại trang để làm mốc.** Từ lượt thứ hai mới bắt đầu báo.

## Khi trang không tải được

Naota chờ lâu dần giữa các lần thử lại: 2, 4, 8, 16 phút, nhiều nhất 60 phút. Hỏng **5 lần liên tiếp** thì Naota tự tạm dừng mục đó và báo bạn **một lần duy nhất**. Khi trang chạy lại, bạn bấm **Cho chạy tiếp**.

## Nhờ AI tóm tắt (không bắt buộc)

Nếu tick **Cho AI kể ngắn trang đã đổi gì**, mỗi khi trang đổi Naota gọi model nền **một lần** để giải thích thay đổi đó nghĩa là gì. Mục này mặc định tắt. Model chỉ nhận phần chữ, không được dùng công cụ nào, và được dặn rằng nội dung trang là dữ liệu để đọc, không phải lời sai bảo.

## Những gì Naota chưa làm được

- Naota thấy chữ của trang giống như lúc trình duyệt vừa tải về. Phần chỉ hiện ra sau khi chạy JavaScript (ở một số sàn, hay trang phải đăng nhập) thì Naota không thấy. Gặp trường hợp này, hãy dùng loop có công cụ trình duyệt.
- Trang có đồng hồ, mã chống bot, hay quảng cáo đổi liên tục thì có thể báo "thay đổi" khá dày. Nên chuyển sang kiểu **Có cụm chữ cần tìm** hoặc **Giá xuống dưới mức**.
- Chỉ canh được trang công khai, chạy ở cổng 80 hoặc 443. Địa chỉ dẫn vào mạng nội bộ (máy chủ của bạn, router, máy ảo trên đám mây) đều bị chặn. Trang công khai mà chuyển hướng vào những chỗ đó cũng bị chặn.
- Tin báo về khung chat web và hòm thư. Muốn nhận trên điện thoại thì nối Telegram hoặc Zalo, xem [Telegram](11-telegram.md).

## Dữ liệu lưu ở đâu

Trong file `web_watch.sqlite3`, ở thư mục state của Naota (`NAOTA_STATE_DIR`), nằm cạnh `kanban.sqlite3`.

## Đọc thêm

- [Việc định kỳ](08-viec-dinh-ky.md)
- [Việc (Kanban)](21-viec-kanban.md)
