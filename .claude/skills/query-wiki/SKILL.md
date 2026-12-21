---
name: Query Wiki
description: "Dùng kiến thức đã có trong bộ não để tổng hợp, so sánh, đặt giả thuyết. Câu trả lời luôn kèm nguồn trích."
description_en: "Use the knowledge already in the Second Brain to synthesise, compare and form hypotheses. Every answer cites its sources."
group: AI
---

# QUERY - trả lời bằng wiki (có trích nguồn, kiến thức cộng dồn)

## Khi nào dùng

Chạy khi người dùng hỏi hay muốn khai thác kiến thức trong bộ não, ví dụ "tổng hợp các khung làm
việc về X", "so sánh A với B và C", "wiki có gì về Y".

Có năm kiểu khai thác: tổng hợp, so sánh, giả thuyết, liệt kê, vẽ cho dễ nhìn. Lúc nào cũng trả lời
kèm nguồn trích, và cất lại những kết quả có giá trị.

## Cách làm: tìm trước, đọc sau

Đọc hết `wiki/index.md` rồi mở trọn từng trang là cách tốn token nhất: chỉ riêng mục lục của một wiki 200
trang đã chừng 20.000 ký tự. Hãy dùng tool `naota_wiki` (chưa thấy thì tìm nó bằng `naota_search_tools`):

1. `naota_wiki` op=search với query là các từ khoá chính của câu hỏi. Kết quả là những đoạn khớp nhất (mỗi
   đoạn có id, tên trang, số dòng) cùng các trang có `[[link]]` nối tới chúng. Câu hỏi nhiều ý thì tìm riêng từng ý.
2. Cần thêm chữ quanh một đoạn: op=read id=<id>. Cần nguyên một mục: op=read page=<tên trang> section=<tiêu đề>.
   Trang dài mà không nêu mục thì tool trả về mục lục để chọn; chỉ đọc cả trang khi thật sự cần.
3. Câu hỏi rộng ("wiki có gì về...", so sánh nhiều chủ đề): gọi op=map trước, chừng 1.500 ký tự, thay cho việc
   đọc `wiki/index.md`.
4. Kết quả bị cắt vì hết ngân sách thì tool nói rõ phần nào bị cắt và cần `max_chars` bao nhiêu. Chỉ tăng khi thật cần.
5. Kết quả đã tính cả `sources/` (trang wiki đứng trước). Vẫn còn thiếu thì ghi nối một dòng vào
   `wiki/_open-questions.md`.
6. Mọi khẳng định cụ thể trong câu trả lời đều có `[[citation]]`. Chỗ nào wiki chưa có thì nói thẳng, không bịa.
7. Câu trả lời có GIÁ TRỊ DÙNG LẠI (một phép so sánh, một phân tích, một cách nối ý mới) thì đề xuất cất thành một trang wiki mới (khám phá cũng được cộng dồn vào bộ não, không trôi mất trong lịch sử chat).

Không có tool `naota_wiki` (đang bị tắt): đọc `wiki/index.md`, đọc các trang liên quan và các trang được `[[link]]`
tới khi cần, còn thiếu thì đọc `sources/`. Bước 5 tới bước 7 vẫn như trên.

7 dạng câu hỏi cho ra câu trả lời tốt: Tổng hợp (bảng so sánh) · So sánh từ 3 thứ trở lên (ma trận) · Giả thuyết (phân tích tác động) · Gắn nhãn hay liệt kê · Vẽ cho dễ nhìn (canvas, sơ đồ) · Dịch, chuyển ngữ · Tự soi lỗ hổng (ghi nối vào open-questions).
