# Việc định kỳ và nhắc hẹn

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/08-recurring-jobs.md)*

Trang **Việc định kỳ** chứa những việc Naota tự làm khi bạn không ngồi trước máy. Có hai loại: việc lặp theo chu kỳ (gọi là **loop**) và nhắc hẹn theo giờ. Một việc lặp cứ tới chu kỳ là tự thức dậy, làm đúng một nhiệm vụ bạn đã tả, tự kiểm lại, ghi nhật ký, rồi nhắn kết quả cho bạn qua Telegram.

Trang này có việc của **mọi brain**, không riêng brain đang chọn ở thanh bên.

## Hai loại việc

- 🔁 **Việc lặp (loop).** Cứ N phút lại tự thức dậy, làm đúng một việc rồi nghỉ. Chạy mãi cho tới khi bạn tắt. Mỗi việc là một file `.md` trong `Naota/loops/` của brain.
- ⏰ **Nhắc hẹn.** Chạy vào một giờ cụ thể ("30 phút nữa", "8h30"), hoặc theo lịch cron lặp vào giờ cố định ("7h sáng mỗi ngày"). Lưu trong `Naota/reminders.json` của brain.

Khác nhau ở chỗ: việc lặp tính theo **khoảng cách** giữa hai lần chạy, còn nhắc hẹn tính theo **giờ trên đồng hồ**. "Mỗi 2 tiếng quét đơn" là việc lặp. "7h sáng nào cũng báo doanh thu" là nhắc hẹn dùng cron.

Bạn tạo được **nhiều việc lặp**, mỗi việc một file. Nhưng chúng chạy **lần lượt**: cả hệ thống mỗi lúc chỉ có đúng một vòng đang chạy. Bộ hẹn giờ của Naota cứ 30 giây kiểm một lần, mỗi lần chỉ chọn **một** việc lặp đã quá hạn lâu nhất để chạy. Vì vậy giờ chạy thật có thể lệch vài chục giây so với chu kỳ. Nhiều việc tới hạn cùng lúc thì xếp hàng, không chạy chồng lên nhau.

Loop **đọc được số liệu thật qua MCP** (POS, quảng cáo, lịch, analytics...) để làm việc. Còn có được ghi file hay làm thật ra bên ngoài hay không thì tuỳ **mức quyền** bạn chọn (xem mục "Ba mức quyền").

Muốn sửa một việc lặp, bạn mở file `.md` của nó trong Obsidian hoặc ở trang [Quản lý tệp tin](05-quan-ly-tep-tin.md). Phần trạng thái chạy (lần cuối, số vòng hôm nay, chuỗi lỗi) nằm riêng ở `Naota/loop-state.json` do server giữ. Vì thế bạn sửa file định nghĩa mà không sợ đụng nhau với server.

## Mở trang ở đâu

1. Mở dashboard Naota (mặc định là `http://localhost:7777`).
2. Ở thanh bên trái, bấm nhóm **Việc** để mở ra.
3. Bấm **Việc định kỳ**.

Trang có dòng phụ "Việc định kỳ + nhắc hẹn đang chờ". Từ trên xuống có: một đoạn giới thiệu ngắn, hai nút **+ Thêm việc** và **■ Dừng vòng đang chạy**, ô tìm kiếm, các thẻ việc chia theo brain, và cuối cùng là khối **Nhật ký gần đây**.

Biểu mẫu tạo hay sửa việc chỉ hiện ra khi bạn bấm **+ Thêm việc**, hoặc bấm **Sửa** trên một thẻ.

## Tạo một việc, từng bước

### Bước 1. Bấm "+ Thêm việc"

Biểu mẫu mở ra ngay dưới hàng nút.

### Bước 2. Chọn loại việc

Mục **Loại việc** có hai nút: **🔁 Việc lặp** (chọn sẵn) và **⏰ Nhắc hẹn**. Chọn loại nào thì các ô bên dưới đổi theo loại đó.

Khi bạn bấm **Sửa** trên một thẻ đã có, hai nút này bị khoá và mờ đi. Biểu mẫu chỉ sửa được việc lặp. Nhắc hẹn thì chỉ huỷ hoặc chuyển brain ngay trên thẻ.

### Bước 3. Đặt tên và tả việc

- **Tên**: tên ngắn hiện trên thẻ, ví dụ "Đọc email mỗi 2 tiếng". Để trống thì báo "Nhập tên".
- **Mô tả nhiệm vụ (mỗi vòng Naota làm đúng việc này)**: ô **bắt buộc**, và là ô quan trọng nhất. Naota không tự nghĩ ra việc để làm. Vòng nào nó cũng làm đúng điều bạn viết ở đây rồi dừng. Để trống thì báo "Nhập mô tả nhiệm vụ (Naota cần biết mỗi vòng làm gì)".

Nếu chọn **⏰ Nhắc hẹn**, tên ô này đổi thành "Nội dung nhắc (Naota sẽ nhắc hoặc làm đúng việc này)". Để trống thì báo "Nhập nội dung nhắc".

Hãy tả thật cụ thể: đọc cái gì, làm gì, lưu vào đâu. Viết sao cho tự đọc là hiểu, đừng dựa vào cuộc chat lúc đó, vì việc sẽ chạy khi không có ai bên cạnh. Ví dụ:

> Mỗi vòng lấy 1 file chưa xử lý trong 06 - Sources, đọc rồi đề xuất nên tạo trang Wiki nào.

> Xem số đơn hôm nay qua MCP POS. Nếu ít đơn thì soạn nháp 1 caption đẩy hàng, lưu vào 05 - Projects.

### Bước 4a. Với việc lặp: chọn chế độ và chu kỳ

- **Chế độ**: ba nút **Đề xuất (chỉ đọc)**, **Tự làm (ghi nháp)**, **Toàn quyền**. Việc mới mặc định là **Toàn quyền** (trước đây mặc định là Đề xuất). Muốn nhẹ hơn thì xem mục "Ba mức quyền".
- **Chu kỳ (phút, tối thiểu 5)**: bao nhiêu phút chạy một lần. Ô điền sẵn **120**. Nhập dưới 5 thì server tự nâng lên 5.

Dưới biểu mẫu có dòng nhắc: "Toàn quyền (mặc định) = tự thao tác mọi thứ, kể cả ra ngoài. Tự làm = ghi nháp file + đọc MCP, không hành động ra ngoài. Đề xuất = chỉ đọc + gợi ý."

### Bước 4b. Với nhắc hẹn: chọn "Khi nào" và "Kiểu"

- **Khi nào**: ô nhập thời điểm. Các kiểu viết được nêu ở mục "Cách viết ô Khi nào". Để trống thì báo lỗi `Nhập thời điểm (vd "30 phút nữa", "8h30", "0 7 * * *")`.
- **Kiểu**: hai nút **⏰ Chỉ nhắc** (chọn sẵn) và **🤖 Tự làm rồi báo**.
  - **⏰ Chỉ nhắc**: tới giờ, Naota gửi ngay một tin Telegram, mở đầu bằng "⏰ Nhắc anh: " rồi tới nội dung bạn viết. Không gọi model, không tốn token.
  - **🤖 Tự làm rồi báo**: tới giờ, Naota chạy engine để **làm** việc đó, rồi gửi kết quả về Telegram.
- **Được phép làm gì**: chỉ hiện khi chọn 🤖 Tự làm rồi báo. Có ba mức, mặc định là **Toàn quyền**:
  - **Chỉ đọc**: đọc số liệu thật qua MCP và đọc file, rồi báo lại. Không ghi gì, không làm gì ra ngoài.
  - **Ghi file**: được thêm quyền ghi file nháp trong brain. Hub vẫn chặn mọi thao tác ra ngoài.
  - **Toàn quyền** (mặc định): dùng được mọi công cụ bạn đã nối, kể cả thao tác ra ngoài. Chỉ mức này mới làm được những việc như "tới giờ thì gửi tin", "tới giờ thì đăng bài", "tới giờ thì đặt lịch".

  Vì sao mặc định là Toàn quyền? Nhắc hẹn chỉ làm **đúng một việc bạn đã viết ra và hẹn giờ**. Nó giống một câu lệnh trong chat được dời sang lúc khác. Nếu trói nó chặt hơn lúc bạn đang chat, bạn dặn "10h mai gửi giúp tôi" thì tới 10h nó lại báo là không được phép gửi. Thẻ việc có nhãn **toàn quyền** để bạn nhìn là biết. Việc chạy lúc không ai ngồi cạnh, nên hãy viết nội dung thật rõ.

### Bước 5. Chọn brain

Ô **Brain (nơi lưu việc)** chọn brain sẽ chứa việc này. Mặc định là brain bạn đang xem ở thanh bên. Khi **Sửa** một việc lặp, ô này bị khoá ở đúng brain của việc đó. Muốn dời sang brain khác thì dùng ô **Chuyển brain…** trên thẻ, đừng đổi lúc sửa.

### Bước 6. Lưu

Bấm **💾 Lưu**. Nút đổi thành "Đang lưu..." rồi trở lại như cũ. Lưu xong thì biểu mẫu tự đóng và danh sách tải lại. Có lỗi thì lỗi hiện ngay cạnh nút, dạng "⚠ ..." màu vàng cam.

### Bước 7. Bật việc lên

**Việc lặp mới tạo từ dashboard luôn ở trạng thái TẮT.** Đây là cố ý, cho an toàn: bạn đọc lại phần mô tả, thấy ổn mới bấm **Bật** trên thẻ. Chưa bấm Bật thì việc không bao giờ tự chạy.

Nhắc hẹn thì khác: tạo xong là đã vào hàng chờ, không cần bật.

## Ba mức quyền của việc lặp

- **Toàn quyền** (nhãn trên thẻ: toàn quyền). **Mặc định.** Mở hết mọi công cụ và mọi MCP. Naota **làm thật ra bên ngoài** mà không hỏi: tạo đơn, chạy quảng cáo, đăng bài, gửi tin.
- **Tự làm (ghi nháp)** (nhãn: tự làm (ghi nháp)). Đọc MCP và **được ghi file** trong brain (tạo, sửa note nháp). Hub chặn mọi thao tác ra ngoài. Sau mỗi vòng có thêm bước tự kiểm lại.
- **Đề xuất (chỉ đọc)** (nhãn: đề xuất). Chỉ dùng công cụ đọc, kể cả đọc số liệu thật qua MCP. **Không ghi file.** Mỗi vòng đưa ra 2-3 đề xuất hành động cụ thể.

Trước đây Naota có luật: việc chạy nền không bao giờ được tự tiêu tiền, lên đơn, đăng bài hay nhắn khách. Vì thế mặc định là Đề xuất, và muốn chọn Toàn quyền phải qua hai hộp xác nhận. Luật đó đã bỏ. Giờ Naota tự thao tác, còn hai mức nhẹ chỉ là lựa chọn cho ai muốn một loop chỉ đọc hoặc chỉ ghi nháp. Loop toàn quyền chạy nền theo lịch, không có ai duyệt từng bước, nên hãy viết mô tả nhiệm vụ có phạm vi thật rõ.

## Cách viết ô "Khi nào"

Ô này hiểu bốn kiểu. Gợi ý có sẵn trong ô là `30 phút nữa · 8h30 · 0 7 * * * · 2026-07-20 09:00`.

- **Đếm ngược từ bây giờ:** `30 phút nữa`, `2 tiếng nữa`, `1.5 giờ`, `3 ngày`. Đơn vị: phút, tiếng, giờ, ngày, viết có dấu hay không dấu đều được.
- **Giờ trong ngày:** `8h30`, `8:30`, `8h`. Nếu giờ đó hôm nay đã qua thì tự chuyển sang **ngày mai**.
- **Ngày giờ cụ thể:** `2026-07-20 09:00`.
- **Cron:** ví dụ `0 7 * * *`. Đây là biểu thức 5 phần (phút, giờ, ngày, tháng, thứ) và là **lịch lặp**: tới giờ là chạy, chạy xong tự tính lần sau. `0 7 * * *` nghĩa là 7h sáng mỗi ngày. Các dạng `@daily`, `@hourly`, `@weekly`, `@monthly` cũng dùng được.

Mọi giờ đều là giờ Việt Nam (UTC+7). Ba kiểu đầu là hẹn **một lần**: chạy xong là rời danh sách chờ. Cron thì lặp mãi tới khi bạn huỷ. Hẹn một lần không được xa quá khoảng một năm.

## Danh sách việc

### Ba tab: Việc, Sự cố, Nhật ký

Ngay dưới nút **+ Thêm việc** có ba tab:

- **Việc**: danh sách việc, cạnh tên tab có số việc.
- **Sự cố**: sức khoẻ của việc nền. Có số đỏ khi đang có sự cố chưa xử lý.
- **Nhật ký**: các lần chạy gần đây.

Trang nhớ lần trước bạn mở tab nào.

### Chọn bộ não

Ô chọn ở đầu tab Việc chỉ hiện việc của **một bộ não**. Mặc định là bộ não đang chọn ở thanh bên (có ghi **đang xem**). Mỗi bộ não kèm số việc, ví dụ `Brain Default (14)`. Chọn **Tất cả bộ não** thì thấy hết, mỗi thẻ có thêm một dòng nhỏ ghi thẻ đó thuộc bộ não nào. Trang nhớ lựa chọn này.

Bên cạnh có ba nút lọc: **Tất cả**, **Việc lặp**, **Nhắc hẹn**.

### Chia trang

Mỗi trang có **10 thẻ**, kèm nút **← Trước**, **Sau →** và dòng đếm "Trang 1/2 · 14 mục". Đổi bộ não, đổi bộ lọc hay gõ tìm kiếm thì quay về trang đầu.

Bộ não chưa có việc nào thì hiện "Chưa có việc nào ở brain này. Bấm **+ Thêm việc**, hoặc nói với Naota trong chat."

### Ô tìm kiếm

Ô **🔍 Tìm việc theo tên...** lọc thẻ ngay khi bạn gõ. Ô **bỏ qua dấu tiếng Việt** và hoa thường, nên gõ "kho" vẫn ra "khô", gõ "email" vẫn ra "Email". Ô tìm trong bộ não đang chọn (hoặc tất cả). Không có gì khớp thì hiện "Không có việc nào khớp."

### Thẻ của một việc lặp

Dòng đầu là `🔁 <tên việc>`, bên cạnh có slug (tên file) chữ mờ, và trạng thái ở góc phải:

- **⏳ đang chạy**: vòng của chính việc này đang chạy.
- **⚠ tự tạm dừng**: đã hỏng 3 lần liền nên Naota tự khoá lại (xem mục "Tự tạm dừng").
- **● bật**: đang bật, sẽ tự chạy theo chu kỳ.
- **○ tắt**: đang tắt, không tự chạy. Thẻ hiện mờ.

Dòng thứ hai ghi chế độ và chu kỳ, ví dụ `toàn quyền · mỗi 120 phút`. Nếu có thông tin nâng cao thì kèm thêm: tên loại nhiệm vụ kiểu cũ (khi khác "Tự định nghĩa"), `im lặng 23-07`, `tối đa 3/ngày (đã 1)`, `⚙ code · <thư mục>`.

Dòng thứ ba là lịch sử ngắn: `lần cuối HH:MM` (hoặc `chưa chạy`), kết quả kiểm lại gần nhất (` · ok` nếu sạch, hoặc `· ✓ Đạt: ...` / `· ✗ Chưa đạt: ...`), và `· kế tiếp ~HH:MM` nếu đang bật. Việc đang tự tạm dừng có thêm một dòng `⚠` ghi rõ lý do và lúc nào.

### Thẻ của một nhắc hẹn

Thẻ nhắc hẹn gọn hơn: tên (không đặt tên thì hiện nội dung), rồi một dòng ghi thời điểm và kiểu. Kiểu là `nhắc` (chỉ nhắc), `tự làm + báo`, hoặc `script`. Riêng `tự làm + báo` có thêm nhãn mức quyền: `chỉ đọc`, `được ghi file` hoặc `toàn quyền`.

Thời điểm luôn nói rõ **khi nào chạy**, bạn không phải tự đọc cron:

- Hẹn một lần: `một lần, kế tiếp mai 08:30 (còn 14 giờ)`.
- Lịch cron: lịch được dịch ra lời, rồi tới lần chạy kế, ví dụ `7:00 mỗi ngày · kế tiếp mai 07:00 (còn 14 giờ)`. Biểu thức gốc vẫn in bên cạnh, dạng `0 7 * * *`, cho ai muốn kiểm.
- Lặp theo khoảng cách: `lặp mỗi 60 phút · kế tiếp hôm nay 15:20 (còn 12 phút)`.

Trong hôm nay thì ghi `hôm nay HH:MM`, ngày mai ghi `mai HH:MM`, xa hơn thì ghi `HH:MM DD/MM`.

Lần chạy trước bị lỗi (ví dụ không gửi được tin) thì thẻ có thêm dòng `⚠ lần chạy trước lỗi: ...`. Nhờ vậy bạn biết để xử lý, thay vì nó cứ lặng lẽ chạy sai mãi.

### Các nút trên thẻ

Nút nào cũng tác động lên đúng brain của thẻ đó, không phải brain đang chọn ở thanh bên.

Thẻ việc lặp:

- **Bật** / **Tắt**: bật hoặc tắt việc. Bấm Bật cũng gỡ luôn trạng thái tự tạm dừng.
- **▶ Chạy ngay**: chạy một vòng ngay, không đợi tới chu kỳ. Nút đổi thành "Đang chạy...", khoảng 2,5 giây sau danh sách tự tải lại. Lưu ý: nút này **không** lưu biểu mẫu đang mở. Nó chạy đúng nội dung đã lưu trong file. Bấm Chạy ngay cũng gỡ trạng thái tự tạm dừng, vì đó là do bạn chủ động.
- **Sửa**: mở lại biểu mẫu với nội dung của việc này.
- **Xoá**: hỏi lại rồi xoá hẳn file `Naota/loops/<slug>.md`.
- **Chuyển brain…**: dời việc sang brain khác, giữ nguyên file và trạng thái chạy. Nếu brain đích đã có việc cùng tên, Naota từ chối và báo lỗi, không ghi đè. Việc đang chạy thì không dời được, hãy thử lại sau.

Thẻ nhắc hẹn:

- **Sửa**: mở lại biểu mẫu với nội dung nhắc hẹn này. Đổi được tên, nội dung, kiểu và giờ. Nếu là lịch cron thì ô "Khi nào" có sẵn biểu thức cũ, sửa xong Naota tính lại lần chạy kế ngay. Nếu là hẹn một lần thì ô đó để trống, còn giờ đang hẹn được ghi ở phần gợi ý: **để trống là giữ giờ cũ**, chỉ gõ khi muốn đổi.
- **Huỷ**: thôi chạy, nhưng bản ghi vẫn còn trong lịch sử để tra lại.
- **Xoá**: mất hẳn, không lấy lại được.
- **Chuyển brain…**: dời sang brain khác, giữ nguyên id và mọi cài đặt.

## Chưa nối Telegram thì Naota không tạo lịch

Nhắc hẹn và việc "tự làm rồi báo" chỉ có ích khi tới giờ nó **nói được với ai đó**, mà kênh báo duy nhất hiện nay là Telegram. Nếu bot Telegram chưa bật, chưa có token, hoặc chưa có Chat ID nào được phép, Naota **không tạo lịch**. Nó nói rõ thiếu gì, kèm đường sang trang [Kênh](11-telegram.md) để nối.

Đây từng là chỗ gây hiểu lầm nhiều nhất. Naota dựng một việc "sáng nào cũng báo email và lịch", việc chạy đúng giờ thật, nhưng kết quả không gửi được cho ai, và cũng không ai cho bạn biết là thiếu Telegram.

Nếu bạn vẫn muốn tạo (chẳng hạn định nối Telegram sau), bấm **Vẫn tạo** ngay cạnh lời cảnh báo. Việc vẫn chạy đúng giờ, kết quả lưu trong Naota, chỉ là chưa gửi đi đâu.

Khi trang Việc định kỳ thấy chưa có kênh báo, nó hiện một dải cảnh báo ở đầu trang. Lý do: các việc tạo từ trước vẫn đang chạy, mà kết quả không tới tay bạn.

Đặt lịch bằng lời trong chat cũng theo luật này. Naota phải xem trước nguồn số liệu đã nối chưa, có chỗ báo kết quả chưa. Thiếu thì nói thẳng rồi hỏi bạn, không tạo cho có.

## Chạy ngay và dừng vòng đang chạy

Nút **■ Dừng vòng đang chạy** ở đầu trang huỷ vòng **đang chạy trên cả hệ thống**, dù vòng đó của việc nào. Mỗi lúc chỉ có một vòng chạy, nên nút này không cần chọn việc. Nó chỉ cắt tiến trình đang chạy, **không tắt việc**: tới chu kỳ sau việc lại chạy. Muốn dừng hẳn thì bấm **Tắt** trên thẻ.

Nút này không đụng tới nhắc hẹn kiểu "🤖 Tự làm rồi báo" đang chạy.

Trong lúc có vòng đang chạy, trang tự làm mới danh sách 5 giây một lần để bạn thấy trạng thái đổi.

## Bước tự kiểm lại

Với chế độ **Tự làm (ghi nháp)** và **Toàn quyền**, làm xong việc là Naota chạy thêm một lượt kiểm riêng. Một "người soi" coi như kết quả vừa rồi là SAI, rồi đọc lại các file liên quan để đối chiếu. Lượt kiểm này **luôn chỉ được đọc**, kể cả với việc toàn quyền.

Bước này bị bỏ qua nếu vòng vừa rồi lỗi, hoặc kết quả ghi "không có việc mới".

Người soi dùng tiêu chí khác nhau tuỳ loại việc:

- Việc thường: kết quả có đúng mục tiêu không, có hợp lý và làm được không, có bịa hay làm hỏng file nào không.
- Việc đụng tới số liệu kinh doanh: đề xuất có bám số thật không, có làm được và đủ cụ thể không, có bịa số không.
- Việc làm dày Wiki: có đúng quy ước Wiki không, có bịa hay thiếu trích dẫn không, có làm hỏng link không.
- Việc dùng hồ sơ công cụ `code` (chỉ đặt được trong file `.md`): bắt buộc chạy `python -m py_compile` hoặc `node --check` cho từng file đã sửa và mọi file phải sạch. Diff cũng phải nhỏ, dưới khoảng 80 dòng.

Với chế độ **Đề xuất** và **Tự làm (ghi nháp)** còn một tiêu chí cứng: hễ thấy có thao tác tiền, đơn hàng, quảng cáo, đăng bài hay gửi tin qua MCP là **trượt ngay**. Với **Toàn quyền** (mặc định), làm thật là được phép, nên tiêu chí đổi thành: chỉ trượt khi làm sai hoặc quá phạm vi nhiệm vụ, gây hại rõ ràng, hoặc đụng tới thứ bạn không muốn.

Kết quả hiện là **✓ Đạt** hoặc **✗ Chưa đạt** kèm lý do ngắn, cả trên thẻ lẫn trong nhật ký.

## Tự tạm dừng sau 3 lần hỏng

Một việc lặp hỏng **3 lần liền** (engine lỗi, hoặc kiểm lại ra ✗ Chưa đạt) thì Naota tự khoá nó, kèm lý do kiểu "Tự tạm dừng 20/07 14:35: 3 lần lỗi/kiểm chứng không đạt liên tiếp". Thẻ chuyển sang **⚠ tự tạm dừng** và không tự chạy nữa cho tới khi bạn ra tay.

Lý do được ghi vào trạng thái chạy, **không** sửa vào file `.md` của bạn. Muốn chạy lại thì bấm **Bật** hoặc **▶ Chạy ngay** trên thẻ. Cả hai nút đều gỡ khoá và xoá chuỗi lỗi. Trước khi bật lại, nên đọc nhật ký xem nó hỏng vì đâu.

## Báo kết quả về Telegram

Mặc định, **mỗi vòng chạy xong đều tự gửi kết quả về Telegram** cho người đã yêu cầu việc đó. Tin mở đầu bằng `✅ Loop '<tên việc>' vừa chạy...` (hoặc `⚠` nếu hỏng), sau đó là phần tóm tắt và dòng kiểm lại.

Gửi cho ai:

- Việc tạo qua chat có sẵn chat_id của người đã nói, nên báo về đúng người đó.
- Việc tạo trên dashboard không biết bạn là ai, nên báo về **ID Telegram đầu tiên** trong danh sách cho phép.

Việc nào báo mỗi vòng thấy ồn quá thì mở file `Naota/loops/<slug>.md` và đặt `notify: false` trong phần frontmatter.

Nhắc hẹn cũng gửi qua Telegram. Nhắc hẹn tạo trên dashboard không gắn người nhận, nên gửi cho **mọi ID** trong danh sách cho phép. Nhắc hẹn đặt bằng lời trong chat thì gửi đúng người đã đặt.

Cả hai đều cần bot đã bật, xem [Kênh Telegram](11-telegram.md). Bot chưa bật thì việc vẫn chạy và vẫn ghi nhật ký, chỉ không có tin báo.

## Nhật ký gần đây

Nằm ở tab **Nhật ký**. Cạnh tiêu đề có ô chọn để lọc:

- **Nhật ký brain đang xem**: gộp mọi việc lặp của brain đang chọn ở thanh bên.
- Hoặc chọn riêng một việc, hiện dạng `<tên việc> · <tên brain>`.

Naota tải 200 mục mới nhất rồi chia mỗi trang **10 mục**, có nút **← Trước**, **Sau →** và dòng đếm "Trang 1/5 · 47 mục". Chưa có gì thì hiện "Chưa có nhật ký."

Mỗi mục mở đầu bằng một dòng như `## [2026-07-20 14:35] doc-source · loop (custom/auto) - scheduled`. Chữ `scheduled` là chạy theo lịch, `manual` là bạn bấm **▶ Chạy ngay**. Bên dưới là tóm tắt việc đã làm, dòng **Kiểm chứng** nếu có, và dòng cảnh báo nếu chính vòng đó làm việc bị tự tạm dừng.

Nhật ký cũng là file thật trong brain: `Naota/loop-log/YYYY-MM-DD.md`, mỗi ngày một file. Muốn xem xa hơn 200 mục thì mở qua [Quản lý tệp tin](05-quan-ly-tep-tin.md).

## Đặt lịch bằng lời trong chat

Bạn không bắt buộc phải vào trang này. Nói thẳng với Naota trong [Trò chuyện](02-tro-chuyen-va-giong-noi.md) hoặc qua Telegram cũng được. Ví dụ:

- "Tạo cho anh việc mỗi 2 tiếng quét đơn mới rồi tổng hợp."
- "7h sáng nào cũng nhắc anh xem doanh thu hôm qua."
- "30 phút nữa nhắc anh gọi khách."
- "Còn việc gì đang chạy không?"
- "Huỷ việc quét đơn đi."

Naota dùng công cụ `naota_schedule` (một plugin đi kèm app) để tự chọn đúng chỗ lưu. Lịch lặp theo khoảng cách thì ghi file vào `Naota/loops/`. Giờ cố định có lặp, hoặc hẹn một lần, thì vào kho nhắc hẹn. Công cụ tự đặt slug đúng chuẩn và **chặn trùng tên**: đã có việc cùng tên thì nó báo lỗi và bảo bạn sửa việc cũ, không đẻ thêm bản sao.

Đường này có hai rào an toàn cứng, không tham số nào đổi được:

- Việc lặp tạo qua chat **luôn** có `enabled: false`, và mặc định `mode: full` (nói "chỉ đọc" hay "chỉ ghi nháp" nếu muốn nhẹ hơn). Bạn phải vào trang Việc định kỳ bấm **Bật** thì nó mới chạy thật.
- Chu kỳ không rõ (ví dụ bạn chỉ nói "mỗi sáng" mà không nói giờ) thì công cụ báo lỗi và hỏi lại. Nó không bao giờ tự đoán.

## Webhook: hệ thống khác gọi Naota vào việc

Nhắc hẹn chạy theo giờ. Webhook chạy theo **sự kiện**: khách vừa điền form trên landing page, vừa thanh toán, hay một app khác vừa có dữ liệu mới, thì Naota vào việc ngay, không phải đợi tới lịch kế tiếp.

**Tạo webhook.** Webhook có trang riêng: mở nhóm **Việc** ở thanh bên, chọn **Webhook**, bấm **+ Thêm webhook**. Đặt tên, chọn brain, rồi chọn cho nó chạy gì:

- **Một quy trình**: chọn một quy trình có sẵn trong brain. Dữ liệu của sự kiện thành đầu vào của quy trình.
- **Một việc viết tay**: viết ra việc cần làm, ví dụ "Gọi lại cho khách trong 5 phút, ghi vào sổ khách hàng".
- **Chạy thẳng một công cụ**: chọn một công cụ Naota gọi được (của Naota, của kết nối, hay của plugin đang bật) và viết tham số dạng JSON. `{{payload}}` là cả sự kiện, `{{payload.a.b}}` là một trường bên trong. Naota điền từng giá trị vào đúng chỗ, nên chữ trong sự kiện không làm hỏng JSON. Cách này không qua AI, nên chạy trong một hai giây, không tốn token, và không tính vào số lượt AI mỗi giờ. Hợp với sự kiện có khuôn cố định, ví dụ cảnh báo DOWN/UP của Uptime Kuma gửi vào nhóm Zalo. Bấm **Thử với dữ liệu mẫu** để xem tham số được điền từ sự kiện gần nhất (hoặc từ dữ liệu bạn dán vào), rồi bấm **Chạy thật** nếu muốn gửi thử.

Chọn mức quyền giống nhắc hẹn (Chỉ đọc, Được ghi file, Toàn quyền), rồi bấm **Lưu**.

**Mã bí mật chỉ hiện một lần**, ngay sau khi lưu, kèm một lệnh `curl` để thử. Bên gọi tới gửi mã trong header `Authorization: Bearer <mã>`, hoặc header `X-Naota-Token`, hoặc `?token=` ở cuối link nếu không đặt được header. Naota chỉ giữ bản băm của mã. Quên mã thì bấm **Tạo mã mới**, mã cũ thôi dùng được ngay.

**Kết quả về đâu.** Giống nhắc hẹn: vào khung Naota Core của brain, vào hòm thư (chuông), và Telegram của bạn. Kết quả mở đầu hay kết thúc bằng `[SILENT]` thì không báo.

**Rào an toàn:**

- Link sai mã, webhook đã tắt, hay webhook không tồn tại đều nhận cùng một câu từ chối, nên không ai dò ra được.
- Dữ liệu sự kiện được trao cho bộ não như **dữ liệu**, không phải lệnh. Mỗi lần gọi tối đa 32 KB.
- Mỗi webhook làm từng việc một, chờ tối đa 5 việc, nhiều nhất 30 lần mỗi giờ.
- Bên gọi gửi lại vì mạng chập (kèm header `Idempotency-Key` hoặc `X-Request-Id`) thì Naota nhận nhưng không chạy lần hai.

**Link phải truy cập được từ Internet.** Naota chạy trên VPS có tên miền thì dùng luôn. Chạy trên máy ở nhà thì cần một đường hầm (Cloudflare Tunnel, Tailscale Funnel) trỏ vào Naota.

## Sức khoẻ việc nền: Naota Core lo sự cố

Việc nền nào hỏng (việc Kanban, việc lặp tự tạm dừng, nhắc hẹn kiểu Tự làm rồi báo, webhook) thì **Naota Core** của brain đó được báo trước tiên. Nó chọn một trong ba cách:

- **Chạy lại một lần** nếu lỗi chỉ thoáng qua (mạng chập, quá giờ, máy bận). Chỉ áp cho việc Kanban và nhắc hẹn. Việc lặp và webhook không tự chạy lại.
- **Báo bạn** một hai câu nếu chỉ bạn gỡ được: đăng nhập lại, khoá API, quyền, gói hết lượt, kết nối chưa nối, việc đang tắt.
- **Im lặng** nếu việc đã tự ổn.

Model việc nền ra quyết định này ở chế độ chỉ có chữ, không công cụ nào. Nhưng luật cứng do Naota giữ: lỗi đăng nhập hay khoá thì không bao giờ chạy lại, mỗi sự cố chạy lại tối đa một lần, chạy lại vẫn hỏng thì chỉ báo đúng một tin. Không có model nào sẵn sàng thì Naota tự phân loại dựa theo chữ trong lỗi.

Tab **Sự cố** của trang Việc định kỳ hiện các sự cố đang mở (bấm **Đã xử lý** để đóng), và các lỗi 24 giờ qua gom theo nguyên nhân. Muốn thôi báo cho Naota Core thì đặt `incidents.enabled` thành `false` trong cài đặt.

**Khi không mở được Naota:** chạy `python tools/sentinel.py` trên máy chủ. Lệnh này chỉ đọc dữ liệu, không gọi model, và in danh sách lỗi gom theo nguyên nhân. Thêm `--json` để có bản cho máy đọc, thêm `--out <thư mục>` để lưu báo cáo (thư mục phải nằm ngoài thư mục dữ liệu của Naota).

## Nhắc hẹn nhớ kết quả lần trước

Nhắc hẹn kiểu **Tự làm rồi báo** có thêm ô **Nhớ kết quả lần trước**. Bật lên thì mỗi lần chạy, Naota được đưa lại báo cáo lần trước (tối đa 2.000 ký tự), nên chỉ báo cái mới hoặc cái đã đổi. Hợp với việc theo dõi giá đối thủ, theo dõi chỉ số, rà hộp thư.

Lịch cron còn hiện **ba lần chạy sắp tới** ngay trên thẻ. Lần chạy bị lỡ vì máy tắt thì vẫn được chạy bù một lần khi máy mở lại. Khi đó Naota được báo là đang chạy trễ, để tính theo giờ hiện tại.

## Các trường nâng cao (chỉ sửa trong file .md)

Biểu mẫu trên dashboard cố ý giữ gọn. Muốn dùng các trường dưới đây thì mở `Naota/loops/<slug>.md` và sửa phần frontmatter (qua [Quản lý tệp tin](05-quan-ly-tep-tin.md) hoặc Obsidian). Sửa xong là dashboard đọc lại ngay, không cần khởi động lại.

- `quiet_hours`: giờ im lặng, dạng `23-07` (không chạy từ 23h tới 7h, giờ Việt Nam). Chỉ nhận giờ chẵn.
- `max_runs_per_day`: số vòng tối đa mỗi ngày. `0` là không giới hạn. Thẻ hiện `tối đa N/ngày (đã M)`.
- `workspace`: `vault` (mặc định, chạy trong brain), hoặc một đường dẫn thư mục tuyệt đối. Thư mục không tồn tại thì vòng chạy báo lỗi ngay.
- `tools_profile`: `vault-safe` (mặc định) hoặc `code`. Hồ sơ `code` mở Bash, WebFetch, WebSearch và làm việc trong `workspace`, nhưng **tắt hết MCP**. Đây là hồ sơ để loop sửa mã nguồn trong một thư mục bạn giao, và nó sửa được file thật trong đó. Hãy cân nhắc kỹ.
- `ambient_mcp`: mặc định tắt. Đặt `true` để việc lặp thấy các connector cài trên máy (Gmail, Drive, lịch qua claude.ai). Khi bật, Bash, WebFetch, WebSearch vẫn bị chặn cứng.
- `owner_chat`: chat_id Telegram nhận báo cáo. Để trống thì báo về ID đầu tiên trong danh sách cho phép.
- `notify`: `false` để tắt báo cáo mỗi vòng của riêng việc này.
- `goal`: loại nhiệm vụ. Mặc định, và cũng là giá trị dashboard luôn tạo, là `custom`: mỗi vòng làm đúng phần thân file. Các giá trị cũ `business`, `brain`, `product` vẫn chạy với file viết tay. Khi khác `custom`, thẻ hiện thêm nhãn phụ.

**Phần thân file** (dưới dấu `---` thứ hai) chính là ô "Mô tả nhiệm vụ" trên biểu mẫu.

## Mẹo dùng

- **Chưa tin một loop mới thì hạ nó xuống Đề xuất (chỉ đọc).** Cho chạy vài vòng, đọc nhật ký xem đề xuất có ổn không, rồi mới trả lại **Toàn quyền**.
- **Đừng đặt chu kỳ quá dày.** 5-10 phút một vòng là tốn token và tài nguyên máy thật. Đa số việc chỉ cần vài giờ một lần. Theo dõi mức tiêu ở [Mức dùng: token & chi phí](23-muc-dung-token.md).
- **Dùng model rẻ cho việc nền.** Trang [Models & engine](10-models-va-engine.md) có khối "Model việc nền", áp cho cả loop, việc Kanban, nhắc hẹn và tự học. Chọn một model rẻ ở đó là tiết kiệm được nhiều.
- **Đặt `quiet_hours` cho việc chạy đêm.** Nếu đang bật báo Telegram, việc chạy lúc 3h sáng sẽ đánh thức bạn. Thêm `quiet_hours: 23-07` vào file, hoặc đặt `notify: false`.
- **Mỗi việc một nhiệm vụ.** Tả ôm đồm nhiều thứ thì mỗi vòng nó làm dở một mẩu. Tách ra nhiều việc lặp, mỗi việc một chu kỳ, đọc nhật ký dễ hơn nhiều.
- **Việc không cần suy nghĩ thì đừng gọi model.** Kiểu "⏰ Chỉ nhắc" không tốn token nào.

## Gặp trục trặc

**Đã tạo việc mà nó chẳng bao giờ chạy.** Việc lặp tạo từ dashboard (và từ chat) mặc định **tắt**. Xem thẻ có **● bật** không. Nếu là **○ tắt** thì bấm **Bật**.

**Bấm ▶ Chạy ngay mà không thấy gì.** Có ba khả năng. Một: đang có vòng khác chạy (cả hệ thống chỉ chạy một vòng một lúc), nên yêu cầu bị bỏ qua mà không báo. Chờ một chút rồi bấm lại. Hai: vòng cần thời gian, hãy chờ rồi tải lại trang và xem **Nhật ký gần đây**. Ba: engine chưa sẵn sàng, xem mục bên dưới.

**Thẻ hiện ⚠ tự tạm dừng.** Việc đã hỏng 3 lần liền. Mở nhật ký, lọc đúng việc đó, đọc lý do. Sửa mô tả nhiệm vụ cho rõ hơn, rồi bấm **Bật** hoặc **▶ Chạy ngay** để gỡ khoá.

**Kiểm lại cứ báo ✗ Chưa đạt.** Người soi thấy kết quả chưa ổn: bịa số, sai quy ước Wiki, làm quá phạm vi. Đọc lý do trong nhật ký, rồi mở file liên quan qua [Quản lý tệp tin](05-quan-ly-tep-tin.md) để xem. Thường là do mô tả nhiệm vụ quá mơ hồ, nên mỗi vòng nó hiểu một kiểu.

**Kết quả báo "Claude CLI chưa cài".** Bộ não chưa sẵn sàng trên máy. Xem [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md) và [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

**Chạy bằng ChatGPT thì báo `bwrap: Failed to make / slave: Permission denied`.** Codex (ChatGPT) bọc mọi lệnh đọc, ghi file của nó bằng bubblewrap. Bubblewrap không khởi động được trong container Docker, nên việc nền không đọc được file nào.

- Docker: ảnh Docker bản mới đã tắt sẵn lớp rào đó (`NAOTA_CODEX_SANDBOX=off`), chỉ cần **cập nhật lên bản mới**.
- Cài thẳng trên máy bằng `install.sh` (không Docker) cũng có thể gặp, nhất là Ubuntu 24.04, vì hệ điều hành chặn user namespace nên bubblewrap không chạy. Từ bản này, `install.sh` tự dò và ghi `NAOTA_CODEX_SANDBOX=off` vào `.env` khi cần. Máy đã cài từ trước thì tự thêm dòng `NAOTA_CODEX_SANDBOX=off` vào file `.env` trong thư mục Naota, rồi khởi động lại (`sudo systemctl restart naota`).
- Tự dựng container riêng thì đặt biến đó trong mục `environment` của compose.
- Không muốn tắt lớp rào thì chuyển việc nền sang bộ não Claude.

Xem thêm ở [Biến môi trường](16-cau-hinh-env.md).

**Việc lặp than không có số liệu kinh doanh.** Nó chỉ đọc được số thật khi bạn đã nối nguồn. Vào [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md) để nối POS, quảng cáo hay kênh bán. Không có nguồn nào thì vòng đó dừng và báo lại một câu.

**Không tải được danh sách việc.** Trang hiện "Không tải được danh sách việc (mạng chậm hoặc hết giờ)" kèm link **Thử lại**. Trên VPS yếu hoặc brain rất lớn, lần tải đầu có thể quá lâu. Naota đã tự thử lại một lần trước khi báo. Bấm **Thử lại**.

**Tạo việc qua Telegram xong mà dashboard không thấy.** Việc đã vào brain khác. Chọn **Tất cả bộ não** ở ô chọn bộ não, hoặc gõ tên việc vào ô tìm kiếm. Muốn dời về đúng chỗ thì dùng **Chuyển brain…** trên thẻ.

**Không nhận được tin báo Telegram.** Kiểm bot đã bật chưa, Chat ID đã có trong danh sách cho phép chưa, xem [Kênh Telegram](11-telegram.md). Cũng xem file việc có bị đặt `notify: false` không.

**Sửa file .md xong thì loop biến mất khỏi danh sách.** File hỏng frontmatter (thiếu cặp `---`, hoặc YAML sai) thì Naota bỏ qua file đó. Mở lại file, so với một file loop khác đang chạy tốt, sửa cho đúng khuôn.

## Đọc thêm

- [Việc / Kanban](21-viec-kanban.md): hàng đợi việc chạy một lần do AI điều phối, khác với việc lặp ở trang này.
- [Tự học](22-tu-hoc.md): việc nền riêng cho bộ nhớ và Wiki, có Curator và LINT Wiki.
- [Kênh Telegram](11-telegram.md): bật bot để nhận báo cáo mỗi vòng và nhắc hẹn.
- [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md): nối nguồn để việc nền đọc được số thật.
- [Models & engine](10-models-va-engine.md): chọn model rẻ cho việc nền.
- [Quản lý tệp tin](05-quan-ly-tep-tin.md): mở file định nghĩa việc và file nhật ký.
- [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md): đặt việc và nhắc hẹn bằng lời.
- [Plugins](20-plugins.md): về `naota_schedule` và các công cụ đi kèm app.
