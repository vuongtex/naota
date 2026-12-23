# Việc định kỳ và nhắc hẹn

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/08-recurring-jobs.md)*

Mục **Việc lặp** (trong trang **Việc cần làm**) chứa những việc Naota tự làm khi bạn không ngồi trước máy. Có hai loại: việc lặp theo chu kỳ (gọi là **loop**) và nhắc hẹn theo giờ. Một việc lặp cứ tới chu kỳ là tự thức dậy, làm đúng một nhiệm vụ bạn đã tả, tự kiểm lại, ghi nhật ký, rồi nhắn kết quả cho bạn qua Telegram.

Trang này có việc của **mọi brain**, không riêng brain đang chọn ở thanh bên.

## Hai loại việc

- 🔁 **Việc lặp (loop).** Cứ N phút lại tự thức dậy, làm đúng một việc rồi nghỉ. Chạy mãi cho tới khi bạn tắt. Mỗi việc là một file `.md` trong `Naota/loops/` của brain.
- ⏰ **Nhắc hẹn.** Chạy vào một giờ cụ thể ("30 phút nữa", "8h30"), hoặc theo lịch cron lặp vào giờ cố định ("7h sáng mỗi ngày"). Lưu trong `Naota/reminders.json` của brain.

Khác nhau ở chỗ: việc lặp tính theo **khoảng cách** giữa hai lần chạy, còn nhắc hẹn tính theo **giờ trên đồng hồ**. "Mỗi 2 tiếng quét đơn" là việc lặp. "7h sáng nào cũng báo doanh thu" là nhắc hẹn dùng cron.

Bạn tạo được **nhiều việc lặp**, mỗi việc một file. Nhưng chúng chạy **lần lượt**: cả hệ thống mỗi lúc chỉ có đúng một vòng đang chạy. Bộ hẹn giờ của Naota cứ 30 giây kiểm một lần, mỗi lần chỉ chọn **một** việc lặp đã quá hạn lâu nhất để chạy. Vì vậy giờ chạy thật có thể lệch vài chục giây so với chu kỳ. Nhiều việc tới hạn cùng lúc thì xếp hàng, không chạy chồng lên nhau.

Loop **đọc được số liệu thật qua MCP** (POS, quảng cáo, lịch, analytics...) để làm việc. Còn có được ghi file hay làm thật ra bên ngoài hay không thì tuỳ **mức quyền** bạn chọn (xem mục "Ba mức quyền").

Muốn sửa một việc lặp, bạn mở file `.md` của nó trong Obsidian hoặc ở trang [Quản lý tệp tin](05-quan-ly-tep-tin.md). Phần trạng thái chạy (lần cuối, số vòng hôm nay, chuỗi lỗi) nằm riêng ở `Naota/loop-state.json` do server giữ. Vì thế bạn sửa file định nghĩa mà không sợ đụng nhau với server.

## Mở ở đâu

1. Mở dashboard Naota (mặc định là `http://localhost:7777`).
2. Ở thanh bên trái, bấm **Việc cần làm**.
3. Ở tab **Việc của Naota**, chọn mục **Việc lặp** trong danh sách các mục.

Trang Việc định kỳ riêng đã bỏ. Giờ nó nằm trong **Việc cần làm**. Link cũ tới trang đó sẽ mở thẳng mục này.

Mục **Việc lặp** có, từ trên xuống:

- Một dòng cho biết **máy này có chạy lịch tự động không**, kèm nút **Tắt ở máy này** (tắt rồi thì nút thành **Mở lại**). Nút này chỉ tắt lịch trên máy đang dùng. Máy khác còn bật thì vẫn chạy lịch.
- Mỗi việc lặp của bộ não đang chọn ở thanh bên là một dòng: việc lặp (loop), nhắc hẹn lặp lại và việc theo dõi trang.
- Chưa có việc nào thì hiện "Chưa có việc nào lặp lại."

Ô tìm ở đầu trang (**Tìm việc bằng tên hay trợ lý...**) cũng lọc mục này. Chỉ dòng nào có tên chứa chữ bạn gõ mới còn lại.

## Tạo một việc

**Việc lặp (loop)** được tạo trong chat (xem mục "Đặt lịch bằng lời trong chat" bên dưới). Bạn nói việc gì và bao lâu một lần, Naota tự viết file. Biểu mẫu trên dashboard tạo **nhắc hẹn**, chạy một lần hay lặp lại đều được.

1. Bấm nút tròn **+** (**Ghi việc**) ở góc dưới bên phải trang. Ở tab **Việc của Naota**, biểu mẫu có tên **Giao việc cho Naota**.
2. **Làm việc gì?**: viết đủ việc cần làm. Việc chạy lúc không có ai bên cạnh, nên câu phải tự hiểu được: đọc gì, làm gì, để kết quả ở đâu. Ví dụ:

   > Đọc số đơn hôm nay qua MCP POS, nếu thấp thì soạn 1 caption khuyến mãi vào 05 - Projects.

3. **Ai lo?**: giữ **Naota**. Chọn **Tự tôi** thì việc thành việc của chính bạn.
4. **Naota làm thế nào**: **Làm xong rồi báo** (tới giờ Naota bật engine, làm việc rồi gửi kết quả) hoặc **Nhắc thôi** (tới giờ Naota chỉ gửi đúng chữ bạn viết, không gọi model, không tốn token).
5. **Lúc nào**: bấm vào rồi chọn ngày và giờ. Để trống thì việc được xếp hàng làm **Khi Naota rảnh**, không đặt lịch.
6. **Lặp**: bấm vào để chọn **Lặp mỗi** [số] [phút, giờ, ngày, tuần, tháng hoặc năm]. Chọn tuần thì tick được các ngày trong tuần. **Không lặp** đưa việc về chạy một lần. **Xong** để đóng. Không chọn lặp thì nhắc hẹn chạy một lần.
7. Với **Làm xong rồi báo**, bạn chọn thêm **Quyền hạn** (**Chỉ gợi ý**, **Viết nháp** hoặc **Được làm hết**, xem bên dưới) và ba ô: **Tới giờ thì gọi điện cho tôi**, **Đọc to lên (kèm một tin thoại)**, **Đối chiếu với lần chạy trước, chỉ báo điều mới**. **Nhắc thôi** vẫn có hai ô đầu.
8. Bấm **Giao đi**. Hiện "Đã giao cho Naota." và dòng mới xuất hiện ở **Việc lặp** (việc không lặp thì nằm ở các mục việc một lần).

Chưa nối kênh báo kết quả thì Naota dừng lại hỏi **Cứ tạo luôn?**. Xem mục "Chưa nối Telegram thì Naota không tạo lịch".

### Sửa một việc lặp

Bấm nút **...** (**Việc khác**) trên dòng việc lặp, rồi bấm **Chỉnh**. Biểu mẫu **Chỉnh loop** có bốn ô:

- **Tên loop**: tên ngắn hiện trên dòng.
- **Mỗi vòng Naota làm việc gì**: nội dung việc. Đây là phần thân file `.md`.
- **Quyền hạn**: **Chỉ gợi ý**, **Viết nháp** hoặc **Được làm hết**. Dòng nhỏ bên dưới giải thích mức vừa chọn.
- **Lặp mỗi (phút, ít nhất 5)**: khoảng cách giữa hai vòng. Nhập dưới 5 thì được nâng lên 5.

Bấm **Lưu lại**. **Việc lặp tạo trong chat luôn bắt đầu ở trạng thái tắt**: đọc lại nội dung một lần, rồi gạt công tắc trên dòng để bật. Chưa bật thì nó không bao giờ chạy.

## Ba mức quyền của việc lặp

- **Được làm hết**. **Mặc định.** Mở hết mọi công cụ và mọi MCP. Naota **làm thật ra bên ngoài** mà không hỏi: tạo đơn, chạy quảng cáo, đăng bài, gửi tin.
- **Viết nháp**. Đọc MCP và **được ghi file** trong brain (tạo, sửa note nháp). Hub chặn mọi thao tác ra ngoài. Sau mỗi vòng có thêm bước tự kiểm lại.
- **Chỉ gợi ý**. Chỉ dùng công cụ đọc, kể cả đọc số liệu thật qua MCP. **Không ghi file.** Mỗi vòng đưa ra 2-3 đề xuất hành động cụ thể.

Trước đây Naota có luật: việc chạy nền không bao giờ được tự tiêu tiền, lên đơn, đăng bài hay nhắn khách. Vì thế mặc định là Đề xuất, và muốn chọn Toàn quyền phải qua hai hộp xác nhận. Luật đó đã bỏ. Giờ Naota tự thao tác, còn hai mức nhẹ chỉ là lựa chọn cho ai muốn một loop chỉ đọc hoặc chỉ ghi nháp. Loop toàn quyền chạy nền theo lịch, không có ai duyệt từng bước, nên hãy viết mô tả nhiệm vụ có phạm vi thật rõ.

## Cách nói giờ trong chat

Biểu mẫu trên dashboard dùng ô chọn ngày giờ và ô chọn lặp lại. Còn trong chat, công cụ `naota_schedule` hiểu giờ viết bằng chữ, theo bốn kiểu:

- **Đếm ngược từ bây giờ:** `30 phút nữa`, `2 tiếng nữa`, `1.5 giờ`, `3 ngày`. Đơn vị: phút, tiếng, giờ, ngày, viết có dấu hay không dấu đều được.
- **Giờ trong ngày:** `8h30`, `8:30`, `8h`. Nếu giờ đó hôm nay đã qua thì tự chuyển sang **ngày mai**.
- **Ngày giờ cụ thể:** `2026-07-20 09:00`.
- **Cron:** ví dụ `0 7 * * *`. Đây là biểu thức 5 phần (phút, giờ, ngày, tháng, thứ) và là **lịch lặp**: tới giờ là chạy, chạy xong tự tính lần sau. `0 7 * * *` nghĩa là 7h sáng mỗi ngày. Các dạng `@daily`, `@hourly`, `@weekly`, `@monthly` cũng dùng được.

Mọi giờ đều là giờ Việt Nam (UTC+7). Ba kiểu đầu là hẹn **một lần**: chạy xong là rời danh sách chờ. Cron thì lặp mãi tới khi bạn huỷ. Hẹn một lần không được xa quá khoảng một năm.

## Mục Việc lặp

Mỗi dòng là một việc lặp của bộ não đang chọn ở thanh bên. Muốn xem việc của bộ não khác thì đổi bộ não ở thanh bên.

### Một dòng có gì

- Bên trái là nút **▶** (**Chạy liền**). Khi việc đang chạy, nút thành **■** (**Ngưng**). Việc đang tắt thì nút ▶ mờ đi, không bấm được.
- Tên việc, rồi nhịp lặp (ví dụ "Hằng ngày", "2 giờ một lần", "30 phút một lần"), rồi **Lượt sau: ...** ghi lần chạy kế tiếp. Đang chạy thì ghi **Đang làm**, đang tắt thì ghi **Đang nghỉ** và cả dòng mờ đi.
- Công tắc bên phải: gạt để **Cho nghỉ** hoặc **Cho chạy tiếp**. Hiện "Đã cho nghỉ." hay "Đã cho chạy tiếp.", kèm cách hoàn tác.
- Nút **...** (**Việc khác**) chứa các thao tác còn lại.

Bấm vào tên việc để xem chi tiết: nhịp lặp, trợ lý, **Naota làm thế nào**, **Quyền hạn**, **Kiểu** (**Vòng lặp**, **Nhắc việc** hay **Canh trang web**) và công tắc **Cho chạy**.

### Menu Việc khác

Menu có gì tuỳ loại việc:

- **Chỉnh**: với việc lặp là biểu mẫu **Chỉnh loop** ở trên; với nhắc hẹn là đúng biểu mẫu lúc tạo. Nhắc hẹn lặp lại giữ nguyên lịch: ô **Lặp** bị khoá khi sửa, bạn chỉ đổi nội dung, cách làm và các ô tuỳ chọn.
- **Bỏ lượt kế tiếp** (chỉ nhắc hẹn lặp lại): bỏ qua lần chạy kế tiếp, lần sau đó vẫn chạy như thường. Hiện "Lần chạy tới đã được bỏ qua."
- **Cho nghỉ** / **Cho chạy tiếp**: giống công tắc trên dòng.
- **Chuyển sang bộ não khác** (chỉ khi bạn có từ hai bộ não): dời việc sang bộ não khác, kèm file và cài đặt. Bộ não kia đã có việc trùng tên thì Naota từ chối, không ghi đè.
- **Xoá đi**: xoá việc. Với việc lặp là xoá file `Naota/loops/<slug>.md`. Hiện "Xoá rồi." kèm một lúc ngắn để hoàn tác.

### Chạy bị lỗi và Sổ ghi

Tab **Việc của Naota** còn hai mục đi cùng việc lặp:

- **Chạy bị lỗi** liệt kê việc **Đã dừng hoặc sắp hỏng** và **Lỗi trong 7 ngày qua**. Bấm **Xử lý xong** để đóng một mục. Dòng "Naota tự thử lại." nghĩa là Naota sẽ tự chạy lại việc đó. "Hiện không có lỗi nào." là mọi thứ ổn.
- **Sổ ghi** liệt kê các lần chạy gần đây, mới nhất ở trên. Mỗi lần có dấu tick hoặc dấu cảnh báo, tên việc và giờ chạy. Bấm vào để đọc nó đã làm gì. Ô tìm cũng lọc được danh sách này.

## Chưa nối Telegram thì Naota không tạo lịch

Nhắc hẹn và việc "làm xong rồi báo" chỉ có ích khi tới giờ nó **nói được với ai đó**, mà kênh báo duy nhất hiện nay là Telegram. Nếu bot Telegram chưa bật, chưa có token, hoặc chưa có Chat ID nào được phép, Naota **không tạo lịch**. Nó nói rõ thiếu gì, kèm đường sang trang [Kênh của tôi](11-telegram.md) để nối.

Đây từng là chỗ gây hiểu lầm nhiều nhất. Naota dựng một việc "sáng nào cũng báo email và lịch", việc chạy đúng giờ thật, nhưng kết quả không gửi được cho ai, và cũng không ai cho bạn biết là thiếu Telegram.

Nếu bạn vẫn muốn tạo (chẳng hạn định nối Telegram sau), chọn đồng ý ở câu hỏi **Cứ tạo luôn?**. Việc vẫn chạy đúng giờ, kết quả lưu trong Naota, chỉ là chưa gửi đi đâu.

Khi chưa có kênh báo nào, trang **Việc cần làm** hiện dải **Chưa có chỗ nhận kết quả** kèm nút **Mở trang Kênh của tôi**. Lý do: các việc tạo từ trước vẫn chạy đúng giờ, mà kết quả không tới tay ai.

Đặt lịch bằng lời trong chat cũng theo luật này. Naota phải xem trước nguồn số liệu đã nối chưa, có chỗ báo kết quả chưa. Thiếu thì nói thẳng rồi hỏi bạn, không tạo cho có.

## Chạy liền và dừng vòng đang chạy

Nút **▶ Chạy liền** trên một dòng chạy luôn một vòng, không đợi tới giờ. Hiện "Đã bắt đầu chạy." Nút chạy theo nội dung đã lưu trong file, không lấy biểu mẫu bạn đang mở dở. Chạy tay một việc lặp cũng gỡ luôn trạng thái tự tạm dừng, vì đây là bạn chủ động.

Khi việc đang chạy, nút thành **■ Ngưng**. Bấm vào chỉ dừng **đúng vòng đó**: "Đã dừng lại. Lịch lặp vẫn còn." Việc **không** bị tắt, tới giờ sau nó lại chạy. Muốn dừng hẳn thì gạt công tắc sang tắt (**Cho nghỉ**).

Muốn dừng mọi lịch tự động trên một máy thì bấm **Tắt ở máy này** ở đầu mục **Việc lặp**.

Trong lúc có vòng đang chạy, trang tự làm mới sau vài giây để bạn thấy trạng thái đổi.

## Bước tự kiểm lại

Với mức **Viết nháp** và **Được làm hết**, làm xong việc là Naota chạy thêm một lượt kiểm riêng. Một "người soi" coi như kết quả vừa rồi là SAI, rồi đọc lại các file liên quan để đối chiếu. Lượt kiểm này **luôn chỉ được đọc**, kể cả với việc toàn quyền.

Bước này bị bỏ qua nếu vòng vừa rồi lỗi, hoặc kết quả ghi "không có việc mới".

Người soi dùng tiêu chí khác nhau tuỳ loại việc:

- Việc thường: kết quả có đúng mục tiêu không, có hợp lý và làm được không, có bịa hay làm hỏng file nào không.
- Việc đụng tới số liệu kinh doanh: đề xuất có bám số thật không, có làm được và đủ cụ thể không, có bịa số không.
- Việc làm dày Wiki: có đúng quy ước Wiki không, có bịa hay thiếu trích dẫn không, có làm hỏng link không.
- Việc dùng hồ sơ công cụ `code` (chỉ đặt được trong file `.md`): bắt buộc chạy `python -m py_compile` hoặc `node --check` cho từng file đã sửa và mọi file phải sạch. Diff cũng phải nhỏ, dưới khoảng 80 dòng.

Với mức **Chỉ gợi ý** và **Viết nháp** còn một tiêu chí cứng: hễ thấy có thao tác tiền, đơn hàng, quảng cáo, đăng bài hay gửi tin qua MCP là **trượt ngay**. Với **Được làm hết** (mặc định), làm thật là được phép, nên tiêu chí đổi thành: chỉ trượt khi làm sai hoặc quá phạm vi nhiệm vụ, gây hại rõ ràng, hoặc đụng tới thứ bạn không muốn.

Kết quả hiện là **✓ Đạt** hoặc **✗ Chưa đạt** kèm lý do ngắn trong nhật ký.

## Tự tạm dừng sau 3 lần hỏng

Một việc lặp hỏng **3 lần liền** (engine lỗi, hoặc kiểm lại ra ✗ Chưa đạt) thì Naota tự khoá nó, kèm lý do kiểu "Tự tạm dừng 20/07 14:35: 3 lần lỗi/kiểm chứng không đạt liên tiếp". Việc không tự chạy nữa cho tới khi bạn ra tay.

Lý do được ghi vào trạng thái chạy, **không** sửa vào file `.md` của bạn. Muốn chạy lại thì gạt công tắc bật lại hoặc bấm **▶ Chạy liền** trên dòng của nó. Cả hai nút đều gỡ khoá và xoá chuỗi lỗi. Trước khi bật lại, nên đọc nhật ký xem nó hỏng vì đâu.

## Báo kết quả về Telegram

Mặc định, **mỗi vòng chạy xong đều tự gửi kết quả về Telegram** cho người đã yêu cầu việc đó. Tin mở đầu bằng `✅ Loop '<tên việc>' vừa chạy...` (hoặc `⚠` nếu hỏng), sau đó là phần tóm tắt và dòng kiểm lại.

Gửi cho ai:

- Việc tạo qua chat có sẵn chat_id của người đã nói, nên báo về đúng người đó.
- Việc tạo trên dashboard không biết bạn là ai, nên báo vào khung chat **Naota Core** của brain, vào chuông, và Telegram của bạn nếu đã nối.

Việc nào báo mỗi vòng thấy ồn quá thì mở file `Naota/loops/<slug>.md` và đặt `notify: false` trong phần frontmatter.

Nhắc hẹn cũng gửi qua Telegram. Nhắc hẹn tạo trên dashboard không gắn người nhận, nên gửi cho **mọi ID** trong danh sách cho phép. Nhắc hẹn đặt bằng lời trong chat thì gửi đúng người đã đặt.

Cả hai đều cần bot đã bật, xem [Kênh Telegram](11-telegram.md). Bot chưa bật thì việc vẫn chạy và vẫn ghi nhật ký, chỉ không có tin báo.

## Nhật ký gần đây

Mục **Sổ ghi** ở tab **Việc của Naota** hiện các lần chạy mới nhất. Bấm vào một lần để xem nó đã làm gì, kèm dòng **Kiểm chứng** nếu có.

Nhật ký còn được ghi thành file thật trong brain: `Naota/loop-log/YYYY-MM-DD.md`, mỗi ngày một file. Mỗi mục mở đầu bằng tiêu đề kiểu `## [2026-07-20 14:35] doc-source · loop (custom/auto) - scheduled`: `scheduled` là chạy theo lịch, `manual` là bạn bấm **▶ Chạy liền**. Mở các file này ở [Quản lý tệp tin](05-quan-ly-tep-tin.md) để xem xa hơn những gì mục Sổ ghi hiện.

## Đặt lịch bằng lời trong chat

Bạn không bắt buộc phải vào trang này. Nói thẳng với Naota trong [Trò chuyện](02-tro-chuyen-va-giong-noi.md) hoặc qua Telegram cũng được. Ví dụ:

- "Cứ 2 tiếng quét đơn mới một lần, gom lại báo anh."
- "Sáng nào 7 giờ cũng nhắc anh coi doanh thu hôm trước."
- "Nhắc anh gọi lại cho khách sau 30 phút nữa."
- "Hiện có việc nào đang chạy không?"
- "Bỏ việc quét đơn đi."

Naota dùng công cụ `naota_schedule` (một plugin đi kèm app) để tự chọn đúng chỗ lưu. Lịch lặp theo khoảng cách thì ghi file vào `Naota/loops/`. Giờ cố định có lặp, hoặc hẹn một lần, thì vào kho nhắc hẹn. Công cụ tự đặt slug đúng chuẩn và **chặn trùng tên**: đã có việc cùng tên thì nó báo lỗi và bảo bạn sửa việc cũ, không đẻ thêm bản sao.

Đường này có hai rào an toàn cứng, không tham số nào đổi được:

- Việc lặp tạo qua chat **luôn** có `enabled: false`, và mặc định `mode: full` (nói "chỉ đọc" hay "chỉ ghi nháp" nếu muốn nhẹ hơn). Bạn phải vào mục **Việc lặp** gạt công tắc bật thì nó mới chạy thật.
- Chu kỳ không rõ (ví dụ bạn chỉ nói "mỗi sáng" mà không nói giờ) thì công cụ báo lỗi và hỏi lại. Nó không bao giờ tự đoán.

## Webhook: hệ thống khác gọi Naota vào việc

Nhắc hẹn chạy theo giờ. Webhook chạy theo **sự kiện**: khách vừa điền form trên landing page, vừa thanh toán, hay một app khác vừa có dữ liệu mới, thì Naota vào việc ngay, không phải đợi tới lịch kế tiếp.

**Tạo webhook.** Webhook có trang riêng: ở thanh bên trái, mở nhóm **Nâng cao**, bấm **Tích hợp**, rồi bấm **+ Tạo webhook**. Đặt tên, chọn brain, rồi chọn cho nó chạy gì:

- **Chạy một quy trình**: chọn một quy trình có sẵn trong brain. Dữ liệu của sự kiện thành đầu vào của quy trình.
- **Một việc bạn tự viết**: viết ra việc cần làm, ví dụ "Gọi lại cho khách trong 5 phút, ghi vào sổ khách hàng".
- **Gọi thẳng công cụ**: chọn một công cụ Naota gọi được (của Naota, của kết nối, hay của plugin đang bật) và viết tham số dạng JSON. `{{payload}}` là cả sự kiện, `{{payload.a.b}}` là một trường bên trong. Naota điền từng giá trị vào đúng chỗ, nên chữ trong sự kiện không làm hỏng JSON. Cách này không qua AI, nên chạy trong một hai giây, không tốn token, và không tính vào số lượt AI mỗi giờ. Hợp với sự kiện có khuôn cố định, ví dụ cảnh báo DOWN/UP của Uptime Kuma gửi vào nhóm Zalo. Bấm **Chạy với dữ liệu thử** để xem tham số được điền từ sự kiện gần nhất (hoặc từ dữ liệu bạn dán vào), rồi bấm **Chạy thật luôn** nếu muốn gửi thử.

Chọn mức quyền giống nhắc hẹn (Chỉ xem, Được ghi file, Được làm hết), rồi bấm **Lưu lại**.

**Mã bí mật chỉ hiện một lần**, ngay sau khi lưu, kèm một lệnh `curl` để thử. Bên gọi tới gửi mã trong header `Authorization: Bearer <mã>`, hoặc header `X-Naota-Token`. Đặt mã ở cuối link kiểu `?token=` thì chỉ webhook tạo từ các bản cũ còn nhận, webhook mới sẽ từ chối. Naota chỉ giữ bản băm của mã. Quên mã thì bấm **Đổi mã**, mã cũ thôi dùng được ngay.

**Kết quả về đâu.** Giống nhắc hẹn: vào khung Naota Core của brain, vào hòm thư (chuông), và Telegram của bạn. Kết quả mở đầu hay kết thúc bằng `[SILENT]` thì không báo.

**Rào an toàn:**

- Link sai mã, webhook đã tắt, hay webhook không tồn tại đều nhận cùng một câu từ chối, nên không ai dò ra được.
- Dữ liệu sự kiện được trao cho bộ não như **dữ liệu**, không phải lệnh. Mỗi lần gọi mặc định tối đa 256 KB, to hơn thì Naota trả mã 413.
- Naota cất sự kiện rồi trả lời ngay bằng mã 202, sau đó mới làm. Mỗi webhook làm từng việc một, việc tới dồn thì xếp hàng. Dồn quá nhiều thì Naota trả mã 429, bên gọi gửi lại sau.
- Mặc định mỗi webhook dùng tối đa 30 lượt AI một giờ. Hết phần thì việc đợi sang giờ sau, không mất.
- Bên gọi gửi lại vì mạng chập (kèm header `Idempotency-Key`; webhook tạo từ các bản cũ nhận cả `X-Request-Id`) thì Naota nhận nhưng không chạy lần hai.

**Link phải truy cập được từ Internet.** Naota chạy trên VPS có tên miền thì dùng luôn. Chạy trên máy ở nhà thì cần một đường hầm (Cloudflare Tunnel, Tailscale Funnel) trỏ vào Naota.

## Sức khoẻ việc nền: Naota Core lo sự cố

Việc nền nào hỏng (việc Kanban, việc lặp tự tạm dừng, nhắc hẹn kiểu Làm xong rồi báo, webhook) thì **Naota Core** của brain đó được báo trước tiên. Nó chọn một trong ba cách:

- **Chạy lại một lần** nếu lỗi chỉ thoáng qua (mạng chập, quá giờ, máy bận). Chỉ áp cho việc Kanban và nhắc hẹn. Việc lặp và webhook không tự chạy lại.
- **Báo bạn** một hai câu nếu chỉ bạn gỡ được: đăng nhập lại, khoá API, quyền, gói hết lượt, kết nối chưa nối, việc đang tắt.
- **Im lặng** nếu việc đã tự ổn.

Model việc nền ra quyết định này ở chế độ chỉ có chữ, không công cụ nào. Nhưng luật cứng do Naota giữ: lỗi đăng nhập hay khoá thì không bao giờ chạy lại, mỗi sự cố chạy lại tối đa một lần, chạy lại vẫn hỏng thì chỉ báo đúng một tin. Không có model nào sẵn sàng thì Naota tự phân loại dựa theo chữ trong lỗi.

Mục **Chạy bị lỗi** hiện việc đang dừng hoặc sắp lỗi (bấm **Xử lý xong** để đóng), và lỗi 7 ngày qua. Muốn thôi báo cho Naota Core thì đặt `incidents.enabled` thành `false` trong cài đặt.

**Khi không mở được Naota:** chạy `python tools/sentinel.py` trên máy chủ. Lệnh này chỉ đọc dữ liệu, không gọi model, và in danh sách lỗi gom theo nguyên nhân. Thêm `--json` để có bản cho máy đọc, thêm `--out <thư mục>` để lưu báo cáo (thư mục phải nằm ngoài thư mục dữ liệu của Naota).

## Nhắc hẹn nhớ kết quả lần trước

Nhắc hẹn kiểu **Làm xong rồi báo** có thêm ô **Đối chiếu với lần chạy trước, chỉ báo điều mới**. Bật lên thì mỗi lần chạy, Naota được đưa lại báo cáo lần trước (tối đa 2.000 ký tự), nên chỉ báo cái mới hoặc cái đã đổi. Hợp với việc theo dõi giá đối thủ, theo dõi chỉ số, rà hộp thư.

Lịch cron luôn biết lần chạy kế tiếp, hiện ở dòng **Lượt sau: ...**. Lần chạy bị lỡ vì máy tắt thì vẫn được chạy bù một lần khi máy mở lại. Khi đó Naota được báo là đang chạy trễ, để tính theo giờ hiện tại.

## Các trường nâng cao (chỉ sửa trong file .md)

Biểu mẫu trên dashboard cố ý giữ gọn. Muốn dùng các trường dưới đây thì mở `Naota/loops/<slug>.md` và sửa phần frontmatter (qua [Quản lý tệp tin](05-quan-ly-tep-tin.md) hoặc Obsidian). Sửa xong là dashboard đọc lại ngay, không cần khởi động lại.

- `quiet_hours`: giờ im lặng, dạng `23-07` (không chạy từ 23h tới 7h, giờ Việt Nam). Chỉ nhận giờ chẵn.
- `max_runs_per_day`: số vòng tối đa mỗi ngày. `0` là không giới hạn.
- `workspace`: `vault` (mặc định, chạy trong brain), hoặc một đường dẫn thư mục tuyệt đối. Thư mục không tồn tại thì vòng chạy báo lỗi ngay.
- `tools_profile`: `vault-safe` (mặc định) hoặc `code`. Hồ sơ `code` mở Bash, WebFetch, WebSearch và làm việc trong `workspace`, nhưng **tắt hết MCP**. Đây là hồ sơ để loop sửa mã nguồn trong một thư mục bạn giao, và nó sửa được file thật trong đó. Hãy cân nhắc kỹ.
- `ambient_mcp`: mặc định tắt. Đặt `true` để việc lặp thấy các connector cài trên máy (Gmail, Drive, lịch qua claude.ai). Khi bật, Bash, WebFetch, WebSearch vẫn bị chặn cứng.
- `owner_chat`: chat_id Telegram nhận báo cáo. Để trống thì báo về ID đầu tiên trong danh sách cho phép.
- `notify`: `false` để tắt báo cáo mỗi vòng của riêng việc này.
- `goal`: loại nhiệm vụ. Mặc định, và cũng là giá trị dashboard luôn tạo, là `custom`: mỗi vòng làm đúng phần thân file. Các giá trị cũ `business`, `brain`, `product` vẫn chạy với file viết tay.

**Phần thân file** (dưới dấu `---` thứ hai) chính là ô "Mỗi vòng Naota làm việc gì" trên biểu mẫu.

## Bảng tra nhanh nút và trạng thái

| Bạn thấy | Nghĩa là / làm gì |
|---|---|
| **Việc cần làm → Việc của Naota → Việc lặp** | Nơi chứa việc lặp |
| **Tắt ở máy này** / **Mở lại** | Tắt hoặc bật lại mọi lịch tự động, chỉ trên máy này |
| Nút tròn **+** (**Ghi việc**) | Mở biểu mẫu; ở tab Naota là **Giao việc cho Naota** |
| **Làm xong rồi báo** / **Nhắc thôi** | Tới giờ thì làm rồi báo, hoặc chỉ gửi đúng chữ bạn viết |
| **Lúc nào** / **Lặp** | Lần chạy đầu, và bao lâu chạy lại một lần |
| **Chỉ gợi ý** / **Viết nháp** / **Được làm hết** | Mức quyền. Mặc định là **Được làm hết** |
| **Giao đi** / **Lưu lại** / **Thôi** | Tạo việc, lưu khi sửa, hoặc đóng biểu mẫu |
| **Tìm việc bằng tên hay trợ lý...** | Lọc các dòng theo tên |
| **▶** (**Chạy liền**) | Chạy luôn một vòng; gỡ cả trạng thái tự tạm dừng |
| **■** (**Ngưng**) | Dừng vòng đang chạy, không tắt việc |
| Công tắc (**Cho nghỉ** / **Cho chạy tiếp**) | Tắt hoặc bật việc |
| **...** (**Việc khác**) | **Chỉnh**, **Bỏ lượt kế tiếp**, **Cho nghỉ**/**Cho chạy tiếp**, **Chuyển sang bộ não khác**, **Xoá đi** |
| **Lượt sau: ...** / **Đang làm** / **Đang nghỉ** | Giờ chạy kế tiếp, đang chạy, hoặc đang tắt |
| **Chạy bị lỗi** | Việc đang lỗi và lỗi 7 ngày qua, có nút **Xử lý xong** |
| **Sổ ghi** | Các lần chạy gần đây, mới nhất ở trên |
| ✓ Đạt / ✗ Chưa đạt | Kết quả bước tự kiểm lại |
| **Cứ tạo luôn?** | Tạo lịch dù chưa nối kênh báo kết quả |

## Mẹo dùng

- **Chưa tin một loop mới thì hạ nó xuống Chỉ gợi ý.** Cho chạy vài vòng, đọc nhật ký xem đề xuất có ổn không, rồi mới trả lại **Được làm hết**.
- **Đừng đặt chu kỳ quá dày.** 5-10 phút một vòng là tốn token và tài nguyên máy thật. Đa số việc chỉ cần vài giờ một lần. Theo dõi mức tiêu ở [Mức dùng: token & chi phí](23-muc-dung-token.md).
- **Dùng model rẻ cho việc nền.** Trang [Models & engine](10-models-va-engine.md) có khối "Model chạy ngầm", áp cho cả loop, việc Kanban, nhắc hẹn và tự học. Chọn một model rẻ ở đó là tiết kiệm được nhiều.
- **Đặt `quiet_hours` cho việc chạy đêm.** Nếu đang bật báo Telegram, việc chạy lúc 3h sáng sẽ đánh thức bạn. Thêm `quiet_hours: 23-07` vào file, hoặc đặt `notify: false`.
- **Mỗi việc một nhiệm vụ.** Tả ôm đồm nhiều thứ thì mỗi vòng nó làm dở một mẩu. Tách ra nhiều việc lặp, mỗi việc một chu kỳ, đọc nhật ký dễ hơn nhiều.
- **Việc không cần suy nghĩ thì đừng gọi model.** Kiểu **Nhắc thôi** không tốn token nào.

## Gặp trục trặc

**Đã tạo việc mà nó chẳng bao giờ chạy.** Việc lặp tạo từ chat mặc định **tắt**. Xem dòng của nó: nếu ghi **Đang nghỉ** và mờ đi thì gạt công tắc để bật.

**Bấm ▶ Chạy liền mà không thấy gì.** Có ba khả năng. Một: đang có vòng khác chạy (cả hệ thống chỉ chạy một vòng một lúc), nên yêu cầu bị bỏ qua mà không báo. Chờ một chút rồi bấm lại. Hai: vòng cần thời gian, hãy chờ rồi tải lại trang và xem **Nhật ký gần đây**. Ba: engine chưa sẵn sàng, xem mục bên dưới.

**Việc lặp tự tạm dừng.** Việc đã hỏng 3 lần liền. Đọc lý do ở mục **Sổ ghi** hoặc **Chạy bị lỗi**, sửa mô tả cho rõ hơn, rồi gạt công tắc bật lại hoặc bấm **▶ Chạy liền** để gỡ khoá.

**Kiểm lại cứ báo ✗ Chưa đạt.** Người soi thấy kết quả chưa ổn: bịa số, sai quy ước Wiki, làm quá phạm vi. Đọc lý do trong nhật ký, rồi mở file liên quan qua [Quản lý tệp tin](05-quan-ly-tep-tin.md) để xem. Thường là do mô tả nhiệm vụ quá mơ hồ, nên mỗi vòng nó hiểu một kiểu.

**Kết quả báo "Claude CLI chưa cài".** Bộ não chưa sẵn sàng trên máy. Xem [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md) và [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

**Chạy bằng ChatGPT thì báo `bwrap: Failed to make / slave: Permission denied`.** Codex (ChatGPT) bọc mọi lệnh đọc, ghi file của nó bằng bubblewrap. Bubblewrap không khởi động được trong container Docker, nên việc nền không đọc được file nào.

- Docker: ảnh Docker bản mới đã tắt sẵn lớp rào đó (`NAOTA_CODEX_SANDBOX=off`), chỉ cần **cập nhật lên bản mới**.
- Cài thẳng trên máy bằng `install.sh` (không Docker) cũng có thể gặp, nhất là Ubuntu 24.04, vì hệ điều hành chặn user namespace nên bubblewrap không chạy. Từ bản này, `install.sh` tự dò và ghi `NAOTA_CODEX_SANDBOX=off` vào `.env` khi cần. Máy đã cài từ trước thì tự thêm dòng `NAOTA_CODEX_SANDBOX=off` vào file `.env` trong thư mục Naota, rồi khởi động lại (`sudo systemctl restart naota`).
- Tự dựng container riêng thì đặt biến đó trong mục `environment` của compose.
- Không muốn tắt lớp rào thì chuyển việc nền sang bộ não Claude.

Xem thêm ở [Biến môi trường](16-cau-hinh-env.md).

**Việc lặp than không có số liệu kinh doanh.** Nó chỉ đọc được số thật khi bạn đã nối nguồn. Vào [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md) để nối POS, quảng cáo hay kênh bán. Không có nguồn nào thì vòng đó dừng và báo lại một câu.

**Tạo việc qua Telegram xong mà dashboard không thấy.** Việc đã vào brain khác. Đổi bộ não ở thanh bên rồi xem lại mục **Việc lặp**. Muốn dời về đúng chỗ thì dùng **Việc khác → Chuyển sang bộ não khác** trên dòng của nó.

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
