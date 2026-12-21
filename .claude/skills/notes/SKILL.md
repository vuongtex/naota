---
name: Notes
description: Cất nguyên văn tin nhắn đang gửi (cả ảnh kèm) vào sources/, rồi đưa lên wiki nếu note có kiến thức dùng lại được.
description_en: "Keep the message being sent, word for word and with its images, in sources/, then lift it into the wiki when it holds reusable knowledge."
group: AI
---

# NOTES - ghi nhanh một note vào bộ não, giữ đúng chữ, lên wiki khi xứng đáng

## Khi nào dùng

Chạy khi người dùng gõ `/notes` (trên web hay Telegram), hoặc bảo "lưu note này", "ghi nhanh cái
này vào brain". Đây là kiểu CHỘP VỘI: cất đúng chữ trước, chưng cất sau nếu có giá trị. Khác với
`ingest-source`, skill dành cho tài liệu đã có sẵn trong `sources/` và lần nào cũng chưng cất.

Trước khi ghi, đọc luật của vault (`CLAUDE.md` hay `AGENTS.md` ở gốc brain).

## Lấy nội dung note ở đâu

- Thân note là phần người dùng gõ SAU `/notes`. Chép ĐÚNG NGUYÊN VĂN: không sửa, không tóm tắt,
  không thêm hay bớt một chữ nào.
- Tài liệu của note là file hay ảnh gửi kèm trong CHÍNH tin nhắn đó (đường dẫn đi kèm tin).
- Chỉ dùng tin nhắn hiện tại. Không lôi câu trả lời trước đó hay các lượt cũ vào.

## Làm theo thứ tự

1. Tìm đúng các thư mục của brain đang dùng: `sources/`, `attachments/`, `wiki/`.
2. Đặt tên file theo mẫu `sources/note-YYYY-MM-DD-HHmm-<vài-chữ-đầu-không-dấu>.md`. Ngày giờ phải
   là giờ thật (có tool datetime thì lấy từ đó); phần đuôi lấy chừng 4 đến 6 chữ đầu của note,
   bỏ dấu, nối bằng gạch ngang.
3. Ghi file source, frontmatter gồm:
   - `type: source`
   - `source_kind: own-note`
   - `status: unprocessed`
   - `created: <YYYY-MM-DD HH:mm>`
   - `tags: [note]`
   Thân file là chữ gốc, NGUYÊN VĂN. Có ảnh kèm thì đảm bảo ảnh nằm trong `attachments/` (chuyển
   vào nếu cần) và nhúng `![[tên-ảnh]]` vào thân. File mà web đã tải lên sẵn trong `sources/` hay
   `attachments/` thì dùng luôn file đó, KHÔNG tạo bản thứ hai.
4. Xét xem có đáng lên wiki không (cùng thước đo với ingest-source): có khái niệm, khung làm việc,
   nguyên lý, quy trình hay điều rút ra dùng lại được thì ĐÁNG. Chuyện tâm sự, việc lặt vặt, lời
   nhắc chốc lát, danh sách đi chợ thì KHÔNG đáng.
5. ĐÁNG thì làm phép INGEST: viết mới hay cập nhật trang trong `wiki/`, giữ đủ 3 kỷ luật (câu nào
   nói cụ thể cũng kèm `[[Nguồn]]`; tách "(mục tiêu)" với "(thực tế tính đến ...)"; trái với trang
   cũ thì thêm mục `## Mâu thuẫn` và ghi nối vào `wiki/_open-questions.md`, KHÔNG ghi đè). Trang nào
   cũng tự đứng được (1-2 câu đầu trang nói nó là gì) và có `aliases:` nếu còn tên gọi khác. Thêm
   vào `wiki/index.md` một dòng link kèm mô tả một dòng. Ghi nối vào `wiki/log.md` dòng
   `## [YYYY-MM-DD] notes | <tên note>` cùng nguồn, trang đã tạo, trang đã cập nhật và điều rút
   ra. Đổi source thành `status: processed`, thêm `processed_at: <...>` và `wiki_links: [...]`.
6. KHÔNG đáng thì để nguyên source (`status: unprocessed`) và KHÔNG chạm vào wiki.
7. Báo lại NGẮN, giọng nói chuyện (không bảng, không gạch ngang dài, không em dash): note đã cất ở
   `[[tên-source]]`; có lên wiki không, có thì trang nào. Có ảnh thì nhúng lại `![...](...)` để
   người dùng xem.

## Phạm vi

Ghi vào `sources/` và `wiki/` là mức `safe`, chạy được vì chính người dùng gõ lệnh. Skill này chỉ
ghi file trong vault, không cần gọi tool nào ra bên ngoài.
