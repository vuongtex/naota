---
name: Ingest Source
description: Đọc kỹ một tài liệu thô rồi chưng cất nó thành các trang wiki trong bộ não, để kiến thức cộng dồn theo thời gian.
description_en: "Read one raw source closely and distil it into wiki pages in the Second Brain, so the knowledge keeps adding up."
group: AI
---

# INGEST - biến một source thành wiki (kiến thức cộng dồn)

## Khi nào dùng

Chạy khi người dùng nói kiểu "tiêu hoá source này", "đưa bài này vào wiki", "đọc file này rồi
ghi lại kiến thức", hoặc khi có file mới được thả vào `sources/`.

Skill bám đúng 3 kỷ luật của vault.

Đọc luật của vault trước (`CLAUDE.md` hay `AGENTS.md` ở gốc brain); file này là các bước làm cụ thể của phép INGEST.

## Trước khi bắt tay
- Xem frontmatter của source: thấy `status: processed` thì DỪNG, báo là đã xử lý rồi và hỏi có muốn làm lại không. `unprocessed` hay chưa có thì làm.
- Xem độ dài. Source dài (từ khoảng 10.000 dòng, một cuốn sách, một bản ghi lời nói) thì BẮT BUỘC đi 3 lượt:
  1. Đọc lướt, lập mục lục theo số dòng (ví dụ "1-1300: giới thiệu"), rồi nhờ người dùng xác nhận phần trọng tâm.
  2. Đọc kỹ từng đoạn chừng 1.000 đến 1.500 dòng và viết wiki NGAY sau mỗi đoạn (nén cả file một lần là rơi mất 25-40% chi tiết).
  3. Tự đặt 5 câu hỏi rải khắp các phần; câu nào wiki chưa trả lời được thì quay lại đọc bổ sung phần đó.

## Làm theo thứ tự
1. Đọc source (cả ảnh nếu có).
2. Tóm 3 đến 5 ý chính; rút ra điều đáng nhớ và khung làm việc; nối với các khái niệm đã có.
3. Xác định trang wiki nào phải tạo mới, trang nào phải cập nhật, trang nào nên gộp (đọc `wiki/index.md` để khỏi trùng).
4. Viết hay cập nhật wiki (mỗi trang một ý, có `[[...]]` trỏ ngược về các trang liên quan), GIỮ ĐỦ 3 KỶ LUẬT:
   - Trích nguồn chặt: câu nào nói cụ thể cũng kết bằng `[[Nguồn]]`.
   - Tách mục tiêu với thực tế: gắn nhãn "(mục tiêu)", "(thực tế tính đến ...)" hay "(cần xác minh)".
   - Trái với trang cũ: thêm mục `## Mâu thuẫn` (giữ cả hai quan điểm kèm nguồn) và ghi nối vào `wiki/_open-questions.md`, KHÔNG ghi đè.
   Thêm vào đó, trang nào cũng phải TỰ ĐỨNG ĐƯỢC (tách khỏi source vẫn hiểu và vẫn tìm ra):
   - Mở trang bằng 1-2 câu định vị: khái niệm này là gì, thuộc chủ đề hay nguồn nào, dùng lúc nào. Càng cần khi ingest source dài theo từng đoạn, vì một đoạn giữa sách thiếu câu định vị thì sau này đọc riêng sẽ không hiểu.
   - Thêm vào frontmatter `aliases: [tên gọi khác, chữ viết tắt, thuật ngữ tiếng Anh]`, để sau này hỏi bằng chữ khác thì tìm kiếm vẫn ra đúng trang.
5. Thêm vào `wiki/index.md` một dòng link kèm mô tả một dòng.
6. Đổi source thành `status: processed`, thêm `processed_at` và `wiki_links: [...]`. Không đáng vào wiki thì đặt `status: skipped` kèm `note`.
7. Ghi nối vào `wiki/log.md`: `## [YYYY-MM-DD] ingest | <tên source>` cùng nguồn, trang đã tạo, trang đã cập nhật và điều rút ra.
8. Source gợi ra việc cần làm thì đề xuất việc đó (chỉ đề xuất). Báo cáo ngắn: tóm tắt, các trang đã chạm, điều rút ra, việc đề xuất.
