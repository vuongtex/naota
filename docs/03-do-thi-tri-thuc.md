# Bản đồ tri thức của brain

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/03-knowledge-graph.md)*

Đồ thị tri thức vẽ các ghi chú trong brain thành một tấm lưới để nhìn. Mỗi chấm sáng là một file Markdown. Mỗi đường nối là một wikilink `[[...]]` từ ghi chú này sang ghi chú kia.

Đồ thị vẽ bằng canvas 2D. Nó không dùng WebGL và không phải tải thư viện nào từ Internet. Ghi chú chưa nối với ai cũng được vẽ. Đồ thị có chế độ tua lại quá trình lớn lên (timelapse), và bạn tắt hẳn được trong Cài đặt.

Muốn biết dữ liệu này từ đâu ra, xem [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md).

## Trên đồ thị có gì

- **Một chấm (node) là một ghi chú** của brain đang chọn. Ghi chú càng nhiều đường nối thì chấm càng to.
- **Một đường nối là một wikilink `[[...]]`** giữa hai ghi chú.
- **Màu của chấm theo thư mục chứa file đó** (thư mục cha gần nhất).
- **Nhãn danh mục** quanh đồ thị nêu các thư mục lớn nhất, mỗi thư mục có bao nhiêu note và chiếm bao nhiêu phần trăm vault.
- **Dải CỘNG SỰ · KỸ NĂNG · QUY TRÌNH** ở dưới cùng đếm số năng lực đang có. Bấm vào một mục là tới đúng trang quản lý mục đó.

## Mở đồ thị ở đâu

1. Mở dashboard. Địa chỉ mặc định là `http://<địa-chỉ-máy>:7777`.
2. Ở thanh bên trái, chọn **Bản đồ bộ não** (mục đầu tiên).
3. Đồ thị nằm ở giữa màn hình.

Khi bạn sang trang khác hoặc mở trình soạn ghi chú, đồ thị tự dừng lại. Về trang **Bản đồ bộ não** hoặc đóng trình soạn thì nó chạy tiếp.

Màn hình hẹp dưới 860px thì Naota chọn giao diện nhẹ và mở thẳng trang **Trò chuyện**.

## Bật, tắt đồ thị

Vào **Hệ thống → Cài đặt**, mở nhóm **Giao diện và bộ não** và tìm thẻ **Sơ đồ bộ não**. Trên thẻ có nút **Ẩn sơ đồ** (hoặc **Hiện sơ đồ** nếu đang tắt).

Khi tắt, Naota không vẽ đồ thị nữa mà mở thẳng trang **Trò chuyện**. Lựa chọn này được lưu trong cài đặt của server.

## Chọn brain để xem

Ô chọn brain ở thanh trên cùng, ngay cạnh chữ NAOTA. Đổi brain thì Naota đổi luôn mọi thứ theo: đồ thị, bộ nhớ, số agent, skill, workflow, cây tệp tin và khung hội thoại.

Bấm vào ô chọn là mở bảng **Chọn bộ não**. Trong bảng có:

- **Tạo bộ não**: tạo brain mới trong thư mục `brains`.
- **Xoá**, ở dòng của từng brain: xoá brain đó, sau khi bạn gõ đúng tên thư mục để xác nhận. Riêng bộ não mặc định thì không xoá được.
- **Mở thư mục ngoài**: chọn một thư mục ghi chú bất kỳ trên máy để làm nguồn.

Thư mục ngoài được thêm vào danh sách để lần sau chọn lại. Bấm **Gỡ khỏi danh sách** ở một nguồn ngoài thì Naota chỉ bỏ nó khỏi menu. Dữ liệu trên ổ đĩa vẫn còn nguyên.

## Xem và di chuyển

- **Kéo nền** để dời cả tấm lưới.
- **Lăn chuột** để phóng to, thu nhỏ.
- **Kéo một chấm** để đặt nó chỗ khác trong chốc lát. Thả ra thì nó tự về chỗ cân bằng.
- **Đưa chuột lên một chấm** để xem tên ghi chú. Chấm đó và các chấm nối với nó sáng lên, phần còn lại mờ đi.
- **Bấm một chấm** để mở ghi chú trong trình soạn.
- **Bấm một nhãn danh mục** để chỉ làm sáng cụm của thư mục đó. Bấm lại nhãn, hoặc bấm ra nền, để bỏ lọc.

Khi các lực kéo đẩy đã yên, Naota tự chỉnh để cả tấm lưới nằm gọn trong khung.

## Mở và sửa ghi chú từ một chấm

1. Bấm vào chấm.
2. Trình soạn ghi chú mở ra ngay trên vùng đồ thị.
3. Đọc, sửa hay tải file về như thường.
4. Bấm ✕ hoặc phím Esc để đóng. Đồ thị chạy lại.

File `.md` có hai chế độ: **Sửa** và **Nguồn**. Các nút trên thanh công cụ:

- **💾 Lưu**: ghi nội dung xuống file. Phím tắt `Ctrl+S`.
- **✎**: đổi tên file.
- **🗑**: xoá ghi chú, có hỏi lại trước.
- **↗**: mở file thô ở tab mới.
- **⤓ Tải**: tải file về máy.
- **⛶**: phóng to hoặc thu nhỏ trình soạn.
- **✕**: đóng trình soạn.

Bấm vào chấm chỉ mở file, không gửi câu hỏi nào vào chat. Muốn Naota tóm tắt hay phân tích ghi chú thì hãy nhờ trong khung hội thoại.

## Ẩn các lớp chữ phủ trên đồ thị

Nút hình con mắt ở góc trên bên phải vùng đồ thị dùng để ẩn hoặc hiện hai thứ:

- các nhãn danh mục;
- dải CỘNG SỰ · KỸ NĂNG · QUY TRÌNH.

Trình duyệt nhớ lựa chọn này, và các tab đang mở cùng đổi theo.

## Tua lại "cuộc đời" của brain

Nút hình đồng hồ, nằm dưới nút con mắt, chiếu lại cảnh brain lớn dần:

1. Ban đầu đồ thị trống trơn.
2. Các note hiện ra lần lượt theo ngày tạo file, cái này cách cái kia chừng 0,16 giây.
3. Đường nối chỉ hiện khi cả hai đầu đã có mặt.
4. Bấm nút lần nữa để dừng. Đồ thị đầy đủ quay lại.

## Màu theo thư mục

Naota dùng một bảng màu tương phản, gán lần lượt mỗi màu cho một thư mục cha. Khi so tên thư mục, Naota bỏ qua số thứ tự đứng đầu như `07 - `. Vì vậy `07 - Wiki` và `Wiki` được coi là một danh mục.

Phần "% Vault" trên nhãn danh mục cũng dùng đúng màu của chấm. Khi đổi giao diện sáng sang tối hay ngược lại, đồ thị đổi sang bảng màu hợp với nền mới, nhưng mỗi thư mục vẫn giữ nhóm màu của nó.

## Dòng đếm số

Góc trên bên trái đồ thị có một dòng như sau:

```text
128 node · 245 liên kết
```

- **node** là số ghi chú đang vẽ, kể cả note chưa có wikilink.
- **liên kết** là tổng số wikilink hợp lệ giữa các ghi chú.

Ngoài ra dòng này có thể hiện **Chờ chút...**, **Lỗi: ...**, hoặc cảnh báo không nạp được thư viện đồ thị.

## Tự cập nhật khi brain thay đổi

Đồ thị theo dõi brain. Có ghi chú mới hay liên kết mới là nó tự cập nhật:

1. Chấm mới phồng lên rồi thu về cỡ bình thường.
2. Dòng đếm số đổi theo và nháy nhẹ.

Nếu đường theo dõi bị đứt, Naota tự nối lại. Ngoài ra còn có một lượt quét định kỳ để bắt những thay đổi lỡ bị sót.

## Đồ thị phản ứng theo giọng nói

- Khi bạn nói hoặc Naota đang đọc câu trả lời, các chấm phồng nhẹ theo độ to của âm thanh.
- Khi Naota chuyển sang **ĐANG NGHĨ**, nhịp của tấm lưới thay đổi.
- Lúc nghỉ, các chấm "thở" nhẹ, mỗi chấm một nhịp lệch nhau.

## Naota dựng đồ thị thế nào

1. Quét tối đa 2.000 file `.md` trong nguồn đang chọn.
2. Mỗi file thành một chấm. Tên chấm là tên file bỏ phần đuôi.
3. Tìm các wikilink `[[...]]`. Mỗi liên kết trỏ tới một file khác thành một đường nối.
4. Hiểu được cả dạng `[[thư-mục/Tên|bí danh]]`: Naota lấy phần tên file để nối.
5. Đếm note theo thư mục cha, chọn ra tối đa 8 thư mục lớn nhất để làm nhãn.

## Gặp trục trặc

- **Đồ thị trống, hoặc có quá ít chấm.** Xem brain đang chọn có đúng không, và nguồn đó có file `.md` không.
- **Không nạp được thư viện đồ thị.** Tải lại trang. Thư viện nằm ngay trên máy chủ Naota, nên lỗi này thường là do trang tải chưa xong, hoặc file tĩnh không được phục vụ.
- **Dòng đếm số báo "Lỗi".** Nguồn ngoài có thể đã đổi đường dẫn, hoặc Naota không còn quyền đọc.
- **Đồ thị đứng im.** Xem bạn có đang ở trang khác, đang mở trình soạn, đang dùng màn hình hẹp, hay đã tắt đồ thị trong Cài đặt.
- **Vào Bản đồ bộ não mà bị chuyển sang Trò chuyện.** Màn hình đang hẹp, hoặc đồ thị đã bị tắt.
- **Chấm mới chưa hiện.** Chờ đường theo dõi tự nối lại, hoặc đổi sang brain khác rồi chọn lại để tải mới.

## Đọc thêm

[Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md) · [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md) · [Quản lý tệp tin](05-quan-ly-tep-tin.md) · [Agents & Workflows](07-agents-va-workflows.md) · [Skills](06-skills.md) · [Sao lưu brain lên GitHub](18-sao-luu-github.md) · [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md)
