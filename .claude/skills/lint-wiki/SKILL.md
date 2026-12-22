---
name: Lint Wiki
description: Khám sức khoẻ wiki của bộ não và trả về danh sách lỗi được đánh số. Không tự sửa nhiều chỗ một lượt.
description_en: "Check the health of the Second Brain wiki and return a numbered list of problems. Never fixes many places in one go."
group: AI
---

# LINT: soi wiki tìm lỗi, chỉ báo, không tự sửa

## Khi nào dùng

Người dùng hỏi kiểu "wiki có lỗi gì không", "lint wiki", "health check bộ não", "rà lại wiki giúp".

## Đi từ bản đồ, không mở từng file

Gọi `naota_wiki` op=map max_chars=6000 đầu tiên. Bản đồ đã liệt kê sẵn trang không ai trỏ tới,
link trỏ vào chỗ không có, và các trang được nối tới nhiều nhất. Hai loại lỗi đầu vì thế có ngay,
khỏi đọc file. Muốn biết hai trang có trùng ý hay một chủ đề còn mỏng thì gọi op=search theo từng
chủ đề cụ thể; đừng đọc cả `wiki/`.

## Tám thứ cần soi

1. Mâu thuẫn: hai trang nói ngược nhau, hoặc mục `## Mâu thuẫn` ghi từ lâu mà chưa ai xử lý.
2. Lỗi thời: trang chưa theo kịp một source mới hơn.
3. Trang mồ côi: không trang nào `[[link]]` tới.
4. Trang còn thiếu: khái niệm được nhắc ở nhiều nơi mà chưa có trang riêng.
5. Link gãy: `[[wikilink]]` trỏ tới file không tồn tại.
6. Trùng nhau: hai trang gần như một, nên gộp.
7. Chỗ trống: mảng kiến thức còn mỏng, cần thêm source hoặc tìm trên web.
8. Câu hỏi treo: mục trong `wiki/_open-questions.md` nằm đó quá lâu.

## Trả kết quả thế nào

Một danh sách đánh số, mỗi dòng nêu: loại lỗi, trang nào (dạng `[[ten-trang]]`), và một câu đề
xuất cách sửa. Lỗi nặng (mâu thuẫn, link gãy) đặt lên trước. Không thấy lỗi loại nào thì bỏ qua
loại đó, không cần ghi "không có".

Luật cứng: chỉ ĐƯA DANH SÁCH. Không tự tay sửa hàng loạt. Người dùng chọn lỗi nào làm trước rồi
bảo sửa từng cái một, như vậy việc dọn wiki luôn nằm trong tầm kiểm soát của họ.
