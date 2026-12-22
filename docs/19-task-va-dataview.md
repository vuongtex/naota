# Việc cần làm và Dataview ngay trong note

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/19-tasks-and-dataview.md)*

Note trong brain của Naota làm được hai việc giống Obsidian:

- Ô việc `- [ ]` **bấm vào là tick, và tự lưu file**.
- Khối ` ```dataview ` **chạy truy vấn thật** ngay trên dashboard. Nó vẽ ra danh sách việc, danh sách note, hay một bảng tổng hợp lấy từ cả brain.

Ý tưởng lấy từ hai plugin quen thuộc của Obsidian là **Tasks** và **Dataview**. Naota tự viết lại bản gọn. Bạn không cần cài Obsidian, cũng không cần cài plugin nào.

## Phần 1. Ô việc bấm được

### Viết một việc thế nào

Mỗi việc là một dòng markdown bình thường:

```markdown
- [ ] Gửi hợp đồng cho đối tác B
- [x] Duyệt mẫu bao bì mới
```

Trước kia các ô này chỉ để nhìn. Muốn tick phải mở chế độ Mã gốc rồi tự đổi `[ ]` thành `[x]`. Bây giờ chỉ cần bấm vào ô vuông. Dấu tick hiện ra, chữ bị gạch ngang, và **file được lưu luôn**. Không phải bấm nút 💾 Lưu.

### Bấm tick được ở những chỗ nào

| Chỗ | Bấm được không |
|---|---|
| **Trang Tài liệu** (mục **Kiến thức** ở thanh bên trái), mở file `.md` ở chế độ **Chỉnh** (bản đã render, là chế độ mặc định) | Được, tick xong tự lưu |
| **Khung sửa file mở ra từ chat** (bấm vào link file trong câu trả lời của Naota) | Được, giống hệt trang Tài liệu |
| **Tin nhắn trong chat** | Không. Tin chat không gắn với file nào nên không có chỗ để ghi |
| **Kết quả của khối dataview** | Được. Naota ghi thẳng vào file gốc chứa việc đó (xem Phần 2) |

### Gõ việc nhanh nhờ menu gợi ý

Ở chế độ **Chỉnh**, Naota có một menu gợi ý giống plugin Tasks, nhưng ít mục hơn cho dễ dùng:

1. Đầu dòng gõ `- [ ]` rồi **bấm phím cách**. Dòng đó thành việc thật, có ô tick. Nếu đang ở trong danh sách gạch đầu dòng thì chỉ cần gõ `[ ]` rồi bấm cách.
2. Đặt con trỏ ở **cuối dòng việc** rồi bấm phím cách. Menu hiện 6 mục: 📅 hạn chót, ⏳ ngày dự kiến, 🛫 ngày bắt đầu, và 3 mức ưu tiên ⏫🔼🔽.
3. Chọn một mục ngày thì hiện tiếp: **Hôm nay / Ngày mai / Cuối tuần / Tuần sau / Chọn ngày…** (mục cuối mở lịch). Chọn xong, Naota chèn kiểu `📅 2026-07-28` vào dòng. Cách viết này đúng chuẩn obsidian-tasks, nên khối truy vấn nào cũng đọc được.

Dùng phím mũi tên lên, xuống và Enter, hoặc bấm chuột. Bấm Esc để đóng. Cứ gõ chữ tiếp thì menu tự tắt, không làm vướng lúc viết.

### Ký hiệu ngày và mức ưu tiên

Naota đọc được các emoji mà plugin obsidian-tasks dùng. Bạn viết chúng ngay trong dòng việc:

| Ký hiệu | Nghĩa | Ví dụ |
|---|---|---|
| 📅 | Hạn chót (due) | `- [ ] Gửi báo giá 📅 2026-08-05` |
| ⏳ | Ngày định làm | `- [ ] Họp với nhà cung cấp ⏳ 2026-08-02` |
| 🛫 | Ngày bắt đầu | `- [ ] Mở bán mùa hè 🛫 2026-06-01` |
| ✅ | Ngày làm xong | Naota tự ghi khi bạn tick |
| 🔺 ⏫ 🔼 🔽 ⏬ | Ưu tiên, từ cao nhất xuống thấp nhất | `- [ ] Trả lời khách phàn nàn ⏫` |

Khi tick, Naota làm giống plugin Tasks:

- Việc **có ký hiệu ngày** (📅, ⏳, 🛫 hoặc 🔁): tick xong được thêm `✅ <ngày hôm nay>`, ví dụ `✅ 2026-07-28`. Bỏ tick thì ngày ✅ bị xoá đi.
- Việc **không có ký hiệu nào** (checklist thường): tick chỉ đổi `[ ]` thành `[x]`. Naota **không** thêm gì vào chữ của bạn.

Việc có 📅 mà đã quá hạn sẽ có nhãn đỏ trong kết quả dataview, nhìn là thấy ngay.

## Phần 2. Khối dataview: hỏi note như hỏi một bảng dữ liệu

### Cách dùng

Trong note bất kỳ, chèn một khối code có tên ngôn ngữ là `dataview`, ví dụ:

````markdown
```dataview
TASK WHERE !completed SORT due ASC
```
````

Khi bạn mở note đó trong Naota, hoặc khi Naota đưa khối này vào câu trả lời chat, bạn sẽ không thấy code nữa. Naota **chạy truy vấn thật** trên mọi note `.md` của brain đang chọn rồi vẽ kết quả. Với ví dụ trên là danh sách việc chưa xong, chia theo từng file, việc nào cũng tick được.

Có ba kiểu truy vấn:

- `TASK`: liệt kê các dòng việc `- [ ]` và `- [x]`, chia theo file, kèm ô tick.
- `LIST`: liệt kê note. Mỗi dòng là một link, bấm vào mở note.
- `TABLE`: vẽ bảng. Mỗi hàng là một note, mỗi cột lấy từ frontmatter hoặc từ thông tin file.

### Viết truy vấn

Thứ tự giống Dataview. Dòng đầu là kiểu truy vấn. Sau đó, nếu cần, thêm `FROM`, `WHERE`, `SORT`, `LIMIT`.

**FROM: chỉ lấy dữ liệu ở một vùng**

- `"thư mục"`: chỉ lấy note trong thư mục đó, gồm cả thư mục con.
- `#tag`: chỉ lấy note có tag đó. Tag có thể nằm trong frontmatter hoặc viết `#tag` trong bài.
- Ghép được nhiều điều kiện: `FROM "05 - Việc" OR #du-an`, `FROM "notes" AND -#luu-tru`. Dấu `-` hoặc `!` nghĩa là loại ra.
- Không ghi `FROM` thì Naota quét cả brain.

**WHERE: lọc theo điều kiện**

- Với `TASK`, có sẵn các trường:
  - `completed`: đã tick hay chưa;
  - `text`: chữ của việc;
  - `due`, `scheduled`, `start`, `done`: các ngày, viết dạng `2026-08-01`;
  - `priority`: 0 là cao nhất, 3 là mặc định, 5 là thấp nhất;
  - `tags`, `file.name`, `file.folder`.
- Với `LIST` và `TABLE`: dùng thẳng tên trường trong frontmatter của note (như `status`, `type`...), cộng thêm `tags`, `file.name`, `file.folder`, `file.mtime`.
- Phép so sánh: `=`, `!=`, `>`, `<`, `>=`, `<=`. Ngày so sánh được vì đều viết `YYYY-MM-DD`.
- Hàm ngày: `date(today)`, `date(tomorrow)`, `date(yesterday)`, `date("2026-12-31")`.
- `contains(text, "khách")` kiểm một chuỗi có chứa chuỗi khác. `contains(tags, "#ban-hang")` kiểm một danh sách có chứa phần tử.
- Ghép điều kiện bằng `AND`, `OR`, `!` và dấu ngoặc `( )` tuỳ ý.

**SORT và LIMIT**

- `SORT <trường> ASC` để xếp tăng dần (mặc định), `DESC` để xếp giảm dần.
- `LIMIT n` để lấy nhiều nhất n kết quả.

**Cột của TABLE**

- Ghi các cột, cách nhau bằng dấu phẩy. Thêm `AS "Tên cột"` để đặt tên cho dễ đọc.
- Cột đầu luôn là link tới file. Không muốn có cột này thì viết `TABLE WITHOUT ID ...`.

### Tick việc ngay trên kết quả truy vấn

Kết quả `TASK` có ô tick như trong note. Bạn tick ở đâu, Naota cũng ghi vào **đúng file gốc** chứa dòng việc, kể cả khi bạn đang ở một note tổng hợp khác.

Có lớp bảo vệ: nếu file gốc vừa bị sửa và dòng việc đã dời chỗ, Naota tìm lại dòng đó theo nội dung. Nếu tìm không chắc, Naota báo "File đã thay đổi" và **không ghi bừa**. Bạn tải lại trang rồi tick lại là xong.

### Mấy ví dụ hay dùng

Mỗi truy vấn dưới đây chỉ có một dòng. Bạn đặt nó vào giữa hai dòng ` ```dataview ` và ` ``` ` như ví dụ ở đầu Phần 2.

| Muốn xem | Dòng truy vấn |
|---|---|
| Việc trễ hạn, việc gấp nhất đứng đầu | `TASK WHERE !completed AND due < date(today) SORT priority ASC` |
| Mười việc sắp tới hạn nhất | `TASK WHERE !completed AND due >= date(today) SORT due ASC LIMIT 10` |
| Việc còn mở trong sổ Daily, tối đa 20 việc | `TASK FROM "01 - Daily" WHERE !completed LIMIT 20` |
| Các note nói về một khách quen | `LIST WHERE contains(file.name, "Anh Tuấn") OR contains(tags, "#anh-tuan")` |

Truy vấn dài thì xuống dòng cho dễ đọc. Ví dụ bảng các dự án chưa xong, dự án vừa sửa đứng đầu:

````markdown
```dataview
TABLE deadline AS "Hạn", status AS "Trạng thái"
FROM "03 - Projects"
WHERE status != "done"
SORT file.mtime DESC
```
````

### Khối ```tasks: viết theo cách của plugin Tasks

Ai quen cú pháp obsidian-tasks thì cứ dùng. Naota đọc được khối ` ```tasks `, ví dụ:

````markdown
```tasks
not done
due before tomorrow
sort by priority
limit 15
```
````

Mỗi dòng là một điều kiện. Các dòng cộng với nhau theo kiểu VÀ, đúng như plugin gốc. Naota hiểu các dòng sau:

- `done` hoặc `not done`;
- `due|scheduled|starts|done|created before|after|on <today|tomorrow|yesterday|YYYY-MM-DD>`. Viết gọn `due today` cũng được. Riêng `happens` được tính gần đúng như `due`;
- `has due date` hoặc `no due date`, và tương tự cho scheduled, start, done, created;
- `description includes <chữ>` hoặc `description does not include <chữ>`;
- `path includes <chữ>` hoặc `path does not include <chữ>`;
- `tag includes #x` hoặc `tags do not include #x`;
- `priority is [above|below] high|medium|low|none|highest|lowest`;
- `sort by due|priority|description|path|... [reverse]`, và `limit N` hoặc `limit to N tasks`;
- `group by ...`, `hide ...`, `show ...`, `short mode`, `explain`: Naota lặng lẽ bỏ qua, kết quả không đổi.

Gặp dòng chưa hiểu (ví dụ `filter by function`), khối hiện cảnh báo nói rõ dòng nào bị bỏ qua. Các dòng khác vẫn chạy.

### Nút "+ Thêm việc": thêm việc ngay trên khối

Khối nào ra danh sách việc (` ```tasks ` hoặc `TASK`) cũng có nút **+ Thêm việc** ở góc phải phía trên. Bấm vào sẽ hiện ô gõ nội dung và ô chọn hạn (không bắt buộc). Bấm Enter hoặc nút Thêm là xong.

Việc mới được ghi vào file **`Task Inbox.md`** trong thư mục dashboard của brain. Nếu bạn chọn ngày thì có thêm `📅 hạn`. Mọi khối trên trang tự làm mới ngay. Hãy coi Task Inbox như hộp thư việc: ghi nhanh vào đó, lúc rảnh thì chuyển về đúng sổ Daily hoặc Weekly.

File này **chỉ sinh ra ở lần đầu bạn thêm việc**. Không bao giờ bấm "+ Thêm việc" thì file không có, nên thư mục Dashboard không bị một file rỗng nằm đó.

Naota **tự tìm** thư mục dashboard chứ không cố định một tên. Thư mục cấp 1 nào của brain tên là `dashboard` thì được chọn. Không phân biệt hoa thường, và được có số thứ tự phía trước như `00 - Dashboard`, `01 - dashboard`, `02_Dashboard`. Chỉ khi brain chưa có thư mục nào như vậy, Naota mới tạo `00 - Dashboard`.

### Trang Dashboard có sẵn

Thư mục dashboard thuộc cấu trúc chuẩn của brain. Brain mới có sẵn `00 - Dashboard` và một file mẫu là `Dashboard.md`. File này chứa các khối tasks: việc quá hạn, việc hôm nay, việc sắp tới, việc chưa có hạn. Brain cũ chưa có thì banner cấu trúc vault có nút để tạo thêm. File mẫu chỉ tạo khi chưa có. Bạn sửa gì, Naota giữ nguyên.

`Task Inbox.md` **không** thuộc bộ file mẫu. Nó chỉ xuất hiện khi bạn bấm "+ Thêm việc" lần đầu. Brain cũ đã có file này mà bạn không dùng thì cứ xoá, Naota sẽ không tạo lại.

### Những gì chưa có

Đây là bản gọn, chỉ làm phần người ta dùng nhiều nhất. Hiện chưa có:

- `dataviewjs` (khối chạy JavaScript). Gặp khối này, Naota hiện thông báo rõ chứ không im lặng.
- `FLATTEN`, `GROUP BY` tuỳ ý (riêng TASK đã tự chia theo file), và hàm `dur(...)` để cộng trừ thời gian.
- Viết `[[link]]` sau `FROM`.

Viết cú pháp chưa hỗ trợ thì khối hiện lỗi kèm nguyên câu truy vấn để bạn sửa. Trang không bao giờ bị vỡ.

### Tốc độ và giới hạn

Dataview được làm để vault lớn vẫn chạy mượt. Naota tự tiết kiệm ở mấy chỗ:

- **Chuẩn bị sẵn khi khởi động.** Server bật xong là tự dựng chỉ mục cho mọi brain (chạy nền). Lần đầu mở dashboard không phải chờ đọc cả vault.
- **Chỉ đọc lại file vừa đổi.** Chỉ mục note nằm trong RAM của server. Mỗi lần gọi, server chỉ đọc lại những file vừa sửa (so thời gian sửa và dung lượng), phần còn lại dùng bản cũ. Vault vài nghìn note thì lần đầu sau khi bật server hơi chậm, các lần sau chỉ mất vài chục ms.
- **ETag / 304.** Không note nào đổi thì server trả về gói rỗng, trình duyệt dùng lại kết quả cũ.
- **FROM giúp quét ít hơn.** Truy vấn có `FROM "thư mục"` chỉ quét đúng thư mục đó. Vì vậy **nên ghi FROM một thư mục cụ thể** khi được. Ví dụ chỉ cần sổ nhật ký thì viết `FROM "01 - Daily Log" OR "02 - Weekly Log" OR "03 - Monthly Log" OR "04 - Future Log"`, nhanh hơn nhiều so với quét cả vault. Riêng `FROM` chỉ có `#tag` thì vẫn phải quét cả brain, vì tag nằm rải rác khắp nơi.

Giới hạn hiện có:

- Mỗi brain lập chỉ mục tối đa **20.000 note**. File `.md` nặng hơn 1MB và các thư mục ẩn (`.git`, `.obsidian`, `.trash`...) bị bỏ qua.
- Trình duyệt giữ kết quả khoảng **15 giây** rồi mới hỏi lại server. Vừa sửa note mà khối chưa đổi thì chờ vài giây rồi mở lại note có khối đó. Tick việc thì cập nhật ngay, không phải chờ.
- Dòng `- [ ]` nằm **trong khối code** của note khác (ví dụ code mẫu) không bị tính là việc.

## Gặp trục trặc

- **Bấm ô tick không được.** Xem bạn đang ở chế độ **Chỉnh** (bản render) hay **Mã gốc**. Trong chat thì ô tick vốn chỉ để xem. Nếu vẫn không được, có thể server đang chạy bản cũ: cập nhật rồi tải lại trang (Ctrl+Shift+R).
- **Khối dataview cứ hiện "Đang lấy dữ liệu…".** Server bản cũ chưa có API `/files/mdindex`. Cập nhật Naota rồi khởi động lại server.
- **Kết quả trống dù chắc chắn có việc.** Xem lại `FROM`. Tên thư mục phải đúng từng chữ, có dấu, có số thứ tự (viết `"05 - Việc"`, đừng viết `"Việc"`). Tag phải có dấu `#`.
- **Hiện "File đã thay đổi - tải lại rồi tick lại".** File gốc vừa bị sửa ở chỗ khác, do bạn hoặc do Naota. Tải lại trang để khối chạy lại với dữ liệu mới, rồi tick lại.

Đọc thêm: [Quản lý tệp tin](05-quan-ly-tep-tin.md) (mở và sửa note), [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md) (cấu trúc brain), [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).
