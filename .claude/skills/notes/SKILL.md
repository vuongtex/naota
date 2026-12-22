---
name: Notes
description: Cất nguyên văn tin nhắn đang gửi (cả ảnh kèm) vào sources/, rồi đưa lên wiki nếu note có kiến thức dùng lại được.
description_en: "Keep the message being sent, word for word and with its images, in sources/, then lift it into the wiki when it holds reusable knowledge."
group: AI
---

# NOTES: chộp một ý vào bộ não, sau đó mới tính chuyện wiki

## Khi nào dùng

Người dùng gõ `/notes ...` (web hoặc Telegram), hay nói "lưu note này", "ghi lại vào brain giúp".
Việc chính là GIỮ LẠI ĐÚNG CHỮ của họ ngay lúc này; có đáng đưa lên wiki hay không thì xét sau.
Tài liệu đã nằm sẵn trong `sources/` thì không phải việc của skill này, dùng `ingest-source`.

Đọc luật riêng của vault trước (`CLAUDE.md` hoặc `AGENTS.md` ở gốc brain), vì vault có thể đặt
tên thư mục hay quy ước khác.

## Note gồm những gì

- Chữ: mọi thứ người dùng viết sau `/notes`, giữ y nguyên từng chữ, kể cả lỗi chính tả. Không tóm
  tắt, không sửa câu, không thêm lời mở đầu.
- Đồ kèm: ảnh hay file đính trong CHÍNH tin nhắn này (đường dẫn có trong tin).
- Không gì khác: không lấy câu trả lời trước của trợ lý, không gom các tin cũ hơn.

## Các bước

1. Xác định `sources/`, `attachments/` và `wiki/` của brain đang mở.
2. Đặt tên: `sources/note-YYYY-MM-DD-HHmm-<duoi>.md`. Giờ phải là giờ thật (lấy từ tool ngày giờ
   nếu có). `<duoi>` là 4 đến 6 chữ đầu của note, viết không dấu, nối bằng gạch ngang.
3. Ghi file với phần đầu đúng như sau, rồi thân là chữ gốc:

   ```yaml
   ---
   type: source
   source_kind: own-note
   status: unprocessed
   created: <YYYY-MM-DD HH:mm>
   tags: [note]
   ---
   ```

   Ảnh kèm phải nằm trong `attachments/` (chưa có thì chuyển vào) và được nhúng vào thân bằng
   `![[ten-anh]]`. Nếu web đã tải file lên sẵn trong `sources/` hay `attachments/` thì trỏ tới
   chính file đó, không sinh bản sao.
4. Hỏi: note này có thứ gì người khác đọc vẫn dùng lại được không? Một khái niệm, một khung làm
   việc, một nguyên lý, một quy trình, một bài học: CÓ. Chuyện riêng, việc vặt, lời nhắc tạm,
   danh sách mua sắm: KHÔNG. Thước đo giống hệt `ingest-source`.
5. CÓ thì đưa vào wiki theo đúng ba kỷ luật của ingest:
   - mỗi câu khẳng định cụ thể đều kèm `[[Nguồn]]`;
   - tách rõ "(mục tiêu)" với "(thực tế tính đến ...)";
   - gặp chỗ trái với trang cũ thì thêm mục `## Mâu thuẫn` và ghi nối vào
     `wiki/_open-questions.md`, không xoá chữ cũ.

   Trang mới mở đầu bằng 1 hoặc 2 câu nói nó là gì, có `aliases:` khi khái niệm có tên khác.
   Thêm một dòng vào `wiki/index.md` (link và mô tả ngắn). Ghi nối vào `wiki/log.md` một mục
   `## [YYYY-MM-DD] notes | <ten note>` liệt kê nguồn, trang tạo mới, trang sửa và ý rút ra.
   Cuối cùng sửa source: `status: processed`, thêm `processed_at:` và `wiki_links:`.
6. KHÔNG thì dừng ở bước 3: source giữ `status: unprocessed`, wiki không bị đụng tới.
7. Trả lời vài câu, giọng nói chuyện, không bảng, không gạch dài: đã cất ở `[[ten-source]]`, có
   lên wiki không và lên trang nào. Note có ảnh thì nhúng lại `![...](...)` cho người dùng xem.

## Quyền cần có

Skill chỉ viết file trong vault (`sources/`, `attachments/`, `wiki/`), tức mức `safe`, và chạy
được vì chính người dùng ra lệnh. Không gọi tool nào ra ngoài.
