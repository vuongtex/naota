---
name: Lint Wiki
description: Khám sức khoẻ wiki của bộ não và trả về danh sách lỗi được đánh số. Không tự sửa nhiều chỗ một lượt.
description_en: "Check the health of the Second Brain wiki and return a numbered list of problems. Never fixes many places in one go."
group: AI
---

# LINT - khám sức khoẻ wiki (chỉ trả DANH SÁCH)

## Khi nào dùng

Chạy khi người dùng nói kiểu "health check wiki", "lint wiki", "wiki có lỗi gì không", "rà soát
bộ não".

Mở đầu bằng `naota_wiki` op=map max_chars=6000: kết quả đã kê sẵn các trang mồ côi (loại 3), các link
gãy (loại 5) và những trang được nối tới nhiều nhất, nên không cần mở từng file để dò hai loại đó.
Muốn dò trang trùng nhau và vùng còn mỏng thì gọi op=search theo từng chủ đề, đừng đọc cả wiki.

Rà `wiki/` tìm 8 loại lỗi:
1. Hai trang nói ngược nhau (kể cả mục `## Mâu thuẫn` đã ghi từ trước mà chưa giải quyết).
2. Thông tin đã cũ (trang chưa cập nhật theo source mới hơn).
3. Trang mồ côi (không trang nào `[[link]]` tới).
4. Thiếu trang (khái niệm được nhắc ở nhiều nơi mà chưa có trang riêng).
5. `[[wikilink]]` gãy (trỏ tới file không có).
6. Trùng lặp (hai trang gần như nhau, nên đề xuất gộp).
7. Lỗ hổng (vùng kiến thức còn mỏng, cần thêm source hay tìm trên web).
8. Câu hỏi mở nằm quá lâu trong `wiki/_open-questions.md`.

LUẬT QUAN TRỌNG NHẤT: chỉ TRẢ VỀ một DANH SÁCH đánh số. TUYỆT ĐỐI không tự sửa cả chục chỗ một lúc. Người dùng tự xếp thứ tự ưu tiên rồi bảo sửa từng cái (để việc rà soát không vượt khỏi tầm kiểm soát).
