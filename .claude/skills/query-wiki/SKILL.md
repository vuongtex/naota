---
name: Query Wiki
description: "Dùng kiến thức đã có trong bộ não để tổng hợp, so sánh, đặt giả thuyết. Câu trả lời luôn kèm nguồn trích."
description_en: "Use the knowledge already in the Second Brain to synthesise, compare and form hypotheses. Every answer cites its sources."
group: AI
---

# QUERY: trả lời từ wiki, có trích nguồn, cái hay thì cất lại

## Khi nào dùng

Người dùng muốn khai thác điều bộ não đã biết: "wiki có gì về Y", "gom các khung làm việc về X",
"so A với B và C", "nếu làm Z thì sao".

Năm kiểu việc hay gặp: tổng hợp, so sánh, đặt giả thuyết, liệt kê, vẽ ra cho dễ thấy. Kiểu nào
cũng phải trích nguồn, và kết quả có giá trị thì đề xuất cất lại.

## Tìm đúng đoạn trước, đọc sau

Mở `wiki/index.md` rồi đọc trọn từng trang là đường tốn token nhất: riêng mục lục của wiki 200 trang
đã khoảng 20.000 ký tự. Dùng tool `naota_wiki` (chưa thấy trong danh sách thì tìm bằng
`naota_search_tools`):

1. op=search, query là các từ khoá chính. Tool trả về những đoạn khớp nhất (id, tên trang, số
   dòng) kèm các trang `[[link]]` tới chúng. Câu hỏi có nhiều ý thì tìm từng ý một.
2. Cần thêm ngữ cảnh quanh một đoạn: op=read id=<id>. Cần cả một mục: op=read page=<tên trang>
   section=<tiêu đề>. Không nêu mục với trang dài thì tool đưa mục lục để chọn. Chỉ đọc nguyên
   trang khi thật sự phải vậy.
3. Câu hỏi rộng hoặc so nhiều chủ đề: op=map trước, chừng 1.500 ký tự, thay vì đọc mục lục.
4. Kết quả bị cắt do hết ngân sách thì tool nói phần nào bị cắt và `max_chars` cần là bao nhiêu.
   Chỉ nâng khi đúng là cần.
5. Tìm kiếm đã gồm cả `sources/` (trang wiki xếp trước). Vẫn không có câu trả lời thì ghi nối
   một dòng câu hỏi vào `wiki/_open-questions.md` để lần sau bổ sung.
6. Câu khẳng định cụ thể nào cũng kèm `[[citation]]`. Wiki chưa nói tới thì nói thẳng là chưa có,
   không tự nghĩ ra.
7. Câu trả lời dùng lại được (một bảng so sánh, một phân tích, một cách nối hai ý) thì đề xuất cất
   thành trang wiki mới, để điều vừa tìm ra cộng vào bộ não chứ không chìm trong lịch sử chat.

Không có tool `naota_wiki` (đang bị tắt): đọc `wiki/index.md`, mở các trang liên quan và trang
chúng `[[link]]` tới khi cần, thiếu nữa thì đọc `sources/`. Bước 5 đến 7 giữ nguyên.

## Bảy dạng câu hỏi cho kết quả tốt

- Tổng hợp: ra bảng so sánh.
- So từ ba thứ trở lên: ra ma trận.
- Giả thuyết: phân tích tác động nếu làm khác đi.
- Gắn nhãn hay liệt kê.
- Vẽ cho dễ nhìn: canvas, sơ đồ.
- Dịch, chuyển ngữ.
- Tự soi chỗ wiki còn hổng, rồi ghi nối vào open-questions.
