# Zalo Agent MCP

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/12-zalo-agent-mcp.md)*

> **Naota dính tới Zalo ở BA chỗ khác nhau, đừng nhầm.** Trang này nói về chỗ đầu tiên: bạn đăng nhập
> **chính tài khoản Zalo của mình** để Naota làm việc thay bạn. Hai chỗ còn lại dùng API chính thức,
> an toàn, nhưng chỉ thấy tin người ta nhắn thẳng cho bot.
>
> - **Zalo Agent MCP (trang này):** đứng tên chính bạn, dùng API không chính thức (zca-js), **có** rủi ro bị khoá tài khoản. Đọc được hội thoại cũ, nhắn được cho người chưa quen. Dùng để Naota làm việc thay bạn.
> - **[Kênh Zalo Bot](26-kenh-zalo-bot.md):** một bot riêng, API chính thức, không có rủi ro khoá. Chỉ thấy tin gửi cho bot, không nhắn được cho người chưa quen bot. Dùng để **bạn** nhắn cho Naota.
> - **[Chatbot](25-chatbot.md):** một bot riêng đứng tên Agent, API chính thức, không có rủi ro khoá. Chỉ thấy tin gửi cho bot, không nhắn được cho người chưa quen bot. Dùng để **khách** nhắn cho Naota.
>
> Bật cả ba một lúc cũng được, chúng không giẫm lên nhau.

Naota nối với Zalo cá nhân qua MCP của [`naota-zalo`](https://github.com/vuongtex/naota-zalo), bản CLI Zalo riêng của Naota. Chỉ có đúng một tiến trình MCP lo hết: đăng nhập bằng QR, đọc hay tìm hội thoại, và gửi tin qua các tool của nó.

> `naota-zalo` đi qua API Zalo không chính thức (`zca-js`). Zalo không hỗ trợ kiểu kết nối này, nên tài khoản có thể bị hạn chế hoặc bị khoá. Hãy dùng tài khoản phụ, đừng gửi tự động hàng loạt, và tự chịu trách nhiệm khi dùng.

## Chuẩn bị gì

- Máy hoặc VPS chạy Naota có Node.js 20 trở lên, và tải được từ GitHub (cho lần đầu).
- Một điện thoại đang đăng nhập tài khoản Zalo muốn nối.
- Naota đã chạy và bạn vào được dashboard.

Naota ghim `naota-zalo` theo tag phát hành (hiện là `v1.13.2`) và cài thẳng từ tarball của tag đó trên GitHub, không cần tài khoản npm hay Git. Chỉ thư viện `zca-js` nằm bên dưới là lấy bản chính thức trên npm. Bản riêng này thay cho `zalo-agent-cli` 1.6.2 của tác giả bên ngoài; kết nối đã đăng nhập từ trước tự chuyển sang, không phải quét QR lại.

## Nối bằng mã QR

1. Vào **Kết nối dữ liệu**, tìm **Zalo Agent MCP**, bấm **Nối vào**.
2. Đọc cảnh báo rủi ro, đặt tên gợi nhớ nếu muốn, rồi bấm **Tôi biết rủi ro, cho xem mã QR**.
3. Mở trình quét QR trong app Zalo trên điện thoại, quét mã đang hiện trên dashboard.
4. Thẻ tài khoản hiện ra ở phần **Đã nối** là xong.
5. Cần nối thêm tài khoản thì bấm **＋ Thêm tài khoản**. Mỗi tài khoản có thư mục phiên riêng nên không đè lên nhau.

Nút **Hướng dẫn trên GitHub** trên thẻ Zalo luôn mở đúng trang này: <https://github.com/vuongtex/naota/blob/main/docs/12-zalo.md>

## Đưa tin cũ vào Hội thoại

Vừa đăng nhập Zalo vào Naota thì thẻ Hội thoại chỉ có tin từ lúc bật **Lưu cuộc chat** trở đi. Muốn có cả tin cũ, vào trang Chatbot, thẻ Kênh, chọn tài khoản Zalo, bấm **Chi tiết** rồi bấm **Nhập tin cũ**. Zalo đã gắn bot thì sang thẻ Bot, bấm vào ô Zalo trên thẻ bot đó cũng được.

- Naota lấy những tin naota-zalo tự kéo về mỗi lần kết nối: chừng **2 tuần** gần nhất, vì Zalo không cho lấy xa hơn. Mỗi lần tối đa 5.000 tin.
- **Với nhóm, chỉ có tin từ lúc Zalo được nối ở đây.** Tin nhóm trước đó Zalo không cho lấy.
- Cuộc chat **chưa có tin** nào thì nhập hết phần lấy được. Cuộc chat **đã có tin** thì chỉ thêm những tin **cũ hơn tin đầu tiên** của nó, xếp lên trên cùng theo đúng thứ tự thời gian (trước bản này, cuộc chat đã có tin bị bỏ qua hẳn).
- Bot **không trả lời** các tin này, chúng **không bị tính là chưa đọc**, và nhóm vẫn chỉ giữ 1.000 tin gần nhất như mọi khi.
- Mới quét QR xong thì chờ vài phút cho Zalo tải hết tin cũ rồi mới bấm. Bấm lại nhiều lần cũng không bị trùng.

## Các tool MCP

Nhóm chỉ đọc:

- `zalo_get_messages`: đọc tin mới trong bộ đệm, đọc tiếp bằng `since` (số thứ tự).
- `zalo_get_history`: đọc lại tin cũ của một cuộc chat, có chia trang, kèm `replyTo` và `mentions`. Tin nhóm chỉ đọc được từ lúc Zalo được nối ở đây.
- `zalo_search_history`: tìm trong các tin đã lưu của mọi cuộc chat theo người gửi hoặc theo khoảng ngày.
- `zalo_get_group_joins`: ai đã vào nhóm và vào lúc nào, lọc được theo nhóm, theo người hay theo khoảng ngày.
- `zalo_list_join_requests`: ai đang xin vào một nhóm có bật duyệt.
- `zalo_list_threads`: liệt kê các cuộc chat đang có trong bộ đệm.
- `zalo_search_threads`: tìm nhóm hay người theo tên.
- `zalo_get_labels`: các tag (thẻ phân loại) chủ đã gắn cho cuộc chat trong app Zalo, của một cuộc chat hoặc tất cả (từ naota-zalo 1.6.0).
- `zalo_view_media`: tải hoặc mở ảnh, âm thanh, video trên máy chủ. Bộ não không thấy ảnh qua tool này, xem `zalo_read_images` ở dưới.

Nhóm ghi và nhóm nguy hiểm:

- `zalo_mark_read` (ghi): đánh dấu đã xử lý tới một cursor.
- `zalo_review_join_requests` (nguy hiểm): duyệt hoặc từ chối người xin vào nhóm.
- `zalo_send_message` (nguy hiểm): gửi tin cho một người hoặc một nhóm.
- `zalo_send_file` (nguy hiểm): gửi file (Excel, PDF, Word...) kèm lời nhắn, chỉ với file nằm trong hộp gửi của phiên (xem "Gửi ảnh và file").

Danh sách này theo mã nguồn `naota-zalo` 1.5.0, tên tham số cũng lấy từ đó. Kiểu cuộc chat của `zalo_send_message` là `threadType` (0 là chat riêng, 1 là nhóm), còn `zalo_get_messages` đọc bằng `since` chứ không có `cursor`. Lịch sử chỉ có từ lúc MCP kết nối, cộng phần Zalo gửi lại khi vừa kết nối (chừng hai tuần gần nhất). Tin cũ hơn thì không API nào lấy được. Riêng nhóm thì chỉ có tin từ lúc Zalo được nối ở đây; đọc lại tin nhóm còn thiếu thì kết quả ghi `complete: false` kèm lý do.

### Lúc nào có thể thiếu tin (naota-zalo 1.5.0)

Ba tool đọc tin chỉ đọc kho mà naota-zalo tự gom: tin tới khi đang kết nối, cộng phần Zalo gửi lại mỗi lần vừa kết nối. Sau đó không có cách nào hỏi lại Zalo lịch sử chat riêng. Vì vậy tin tới đúng lúc mất kết nối (Naota khởi động lại hay đang cập nhật, rớt mạng, một phiên Zalo Web khác đang giữ kết nối) chỉ thấy được nếu phần gửi lại mang nó về.

- Kho lịch sử nay **được lưu ra đĩa** (30 ngày) trong thư mục phiên của tài khoản, nên khởi động lại không còn mất sạch.
- Mỗi kết quả đọc có thêm trường `sync`. `sync.complete: false` nghĩa là trong khoảng đó có lúc mất kết nối mà phần gửi lại chưa phủ hết (`sync.gaps` ghi rõ từ lúc nào tới lúc nào). Tức là có thể đang thiếu tin, **chứ không phải** khách chưa trả lời. Khi đó Naota giữ lại bước đang chờ (duyệt, phát hành) và báo chủ.
- Tin tới lúc mất kết nối mà phần gửi lại mang về được thì vào luồng tin mới, có dấu `recovered: true`, nên thẻ Hội thoại cũng thấy.

### Có tin là Naota đọc ngay, không quét theo giờ (naota-zalo 1.10.0)

Trước đây cứ 20 giây Naota lại hỏi `naota-zalo` một lần xem có tin mới không, kể cả những ngày chẳng có tin nào, và tin nhóm phải chờ tới 20 giây bot mới thấy. Từ naota-zalo 1.10.0, `naota-zalo` báo Naota ngay khi có tin (hoặc khi kết nối Zalo rớt rồi nối lại), và Naota chỉ đọc lúc đó.

- Tín hiệu chỉ chạy trong máy (`127.0.0.1`), kèm một mã riêng của lần chạy Naota hiện tại, và không chứa nội dung tin. Tin vẫn được đọc bằng tool `zalo_get_messages` như cũ.
- Naota chỉ coi một tài khoản là "tự báo" khi đã nhận tín hiệu đầu tiên từ đúng tiến trình `naota-zalo` đang chạy. Chưa có tín hiệu (naota-zalo bản cũ, tiến trình vừa dựng lại) thì Naota vẫn đọc theo nhịp 20 giây như trước.
- Mọi tài khoản đều tự báo và không có tin nào đang giữ thì vòng đọc ngủ hẳn, không chạy theo nhịp nào. Nó chỉ thức khi có việc: `naota-zalo` báo có tin, tiến trình `naota-zalo` thoát (Naota đọc ngay một lượt, và lượt đó dựng lại tiến trình), một bot nhận hay rời vị trí, một tài khoản được bật, hoặc một kết nối được lưu ở trang Kết nối dữ liệu.
- Khi có tin đang giữ (chờ khách nhắn xong, chờ chủ tự trả lời), vòng đọc chạy nhịp ngắn để nhả đúng giờ rồi lại ngủ. Việc này không gọi tới `naota-zalo`.
- Muốn tắt cho cả máy: đặt biến môi trường `NAOTA_ZALO_PUSH=0` rồi khởi động lại Naota.

## Duyệt người xin vào nhóm

Với nhóm có bật "duyệt thành viên":

- **Có người xin vào là Naota báo bạn**, qua chuông hòm thư và Telegram của bạn: mỗi nhóm một tin, ghi tên người xin và tên nhóm.
- **Bạn bảo, Naota làm.** Hỏi "ai đang xin vào nhóm Zoom | NAOTA?" thì Naota kể ra; bảo "duyệt hết" hay "duyệt Lan, từ chối Minh" thì Naota làm rồi báo lại kết quả từng người.
- **Bot chuyên trách không bao giờ tự duyệt.** Sự kiện xin vào nhóm không được gửi tới bot.
- Tài khoản Zalo đã quét QR phải là **trưởng hoặc phó nhóm**, không thì Zalo từ chối. Duyệt là thao tác nguy hiểm (thay đổi thành viên nhóm), nên kết nối Zalo phải để mức Toàn quyền.

## Người mới vào nhóm

Naota biết ai vừa vào nhóm và vào **lúc nào**, kể cả người do chính tài khoản của bạn thêm vào:

- **Hỏi lại được.** Hỏi "Tuần này ai mới vào nhóm Zoom | NAOTA?" thì bộ não gọi `zalo_get_group_joins` và trả tên kèm giờ vào. Nhật ký nằm ở `~/.zalo-agent-cli/group-joins.jsonl` trong thư mục phiên của kết nối, giữ 5000 lượt gần nhất, khởi động lại vẫn còn.
- **Bot chuyên trách nhận được sự kiện này.** Ở nhóm đã cho phép bot, mỗi người mới vào là một sự kiện gửi tới Agent của bot, dù mục "Bot nói trong nhóm khi" đang đặt thế nào. Agent làm theo chỉ dẫn của nó (ví dụ chào và hỏi thăm), và câu nó gửi tự tag đúng người mới. Naota **không có câu chào mặc định**: chỉ dẫn của Agent không nhắc gì tới người mới thì bot im. Nhiều người vào cùng lúc mà bot đã hết hạn mức thì bot cũng im, chứ không nói "nhắn hơi nhanh".
- **Giới hạn.** Zalo chỉ báo sự kiện này khi đang kết nối, và danh sách thành viên không có ngày vào nhóm. Người vào trước khi có tính năng này, hoặc vào lúc máy chạy Naota đang tắt, thì không có trong nhật ký.

## Gói Zalo mở rộng (Chợ ứng dụng)

Ba nhóm tool dưới đây (đọc ảnh; gửi ảnh và file; tag người kèm ghi chú, nhắc hẹn, poll) bù đúng những chỗ MCP chuẩn còn thiếu. Chúng nằm trong gói **`naota.zalo`** trên Chợ ứng dụng chứ không đi sẵn trong app, để ai không dùng Zalo thì khỏi phải mang theo:

- **Quét QR Zalo xong là Naota mời cài gói**, qua đúng màn hình đồng ý của kho: kể ra từng file mã, công tắc "Cài xong thì bật luôn" bật sẵn vì bạn vừa tự nối Zalo. Bấm Cài là có đủ tool.
- **Máy đã nối Zalo từ trước** thì trang Kết nối dữ liệu hiện dải nhắc với nút **Cài gói đi kèm**. Naota không bao giờ tự cài một gói có mã mà không hỏi.
- Kết nối Zalo, thẻ Hội thoại và chatbot Zalo vẫn nằm trong app, chạy bình thường dù chưa cài gói. Thiếu gói thì chỉ thiếu các tool mở rộng.

## Đọc ảnh trong nhóm

MCP của Zalo chỉ trả **đường link** của ảnh, giữ tin trong 2 giờ, còn `zalo_view_media` mở ảnh bằng trình xem ảnh của máy chủ chứ không đưa ảnh cho bộ não. Vì vậy gói `naota.zalo` có thêm tool `zalo_read_images` (mức Ghi, vì lưu ảnh vào brain): lấy ảnh người ta gửi trong nhóm về brain rồi cho bộ não biết trong ảnh có gì.

Cứ nói trong chat như thường, ví dụ “xem ảnh hoá đơn chị Lan vừa gửi trong nhóm Kinh doanh”.

- **Ảnh lấy thẳng từ Zalo**, không dựa vào bộ đệm 2 giờ của MCP: Naota hỏi Zalo các tin gần nhất của nhóm (mặc định 30, tối đa 100) và lấy tối đa 8 ảnh mới nhất. Chat riêng thì chỉ lấy được ảnh còn trong bộ đệm MCP.
- **Ảnh được lưu vào `attachments/zalo/<id nhóm>/`** của brain, nên hiện ngay trong khung chat.
- **Bộ não nào cũng "thấy" ảnh.** Claude Code và Codex tự mở file ảnh. Các engine API (OpenRouter, Gemini...) không tự xem ảnh được, nên ChatGPT trên gói bạn đang đăng nhập sẽ nhìn ảnh rồi tả lại, chép nguyên văn chữ và số trong ảnh. Chưa đăng nhập ChatGPT ở trang Chọn Models thì vẫn tải được ảnh, chỉ thiếu phần tả.

Phần ChatGPT xem ảnh nằm sẵn trong app (plugin `image-chatgpt`, tool `naota_describe_image`), nên xem được mọi ảnh khác trong brain, dù có cài gói Zalo hay không.

## Gửi ảnh và file

`zalo_send_message` ở trên **chỉ gửi chữ**. Muốn gửi ảnh (ví dụ ảnh Naota vừa tạo) hay file (báo cáo PDF, bảng tính) thì dùng tool `zalo_send_image` trong gói `naota.zalo` (mức nguy hiểm, cần Toàn quyền): gửi ảnh hoặc file kèm lời nhắn, bằng đúng tài khoản Zalo bạn đã quét QR.

Cứ nói trong chat như thường, ví dụ “gửi ảnh này cho nhóm Kinh doanh” hay “gửi báo cáo tháng 7 cho anh Nam qua Zalo”.

Ba điều nên biết:

- **Chỉ gửi được file nằm trong bộ não đang dùng.** Đây là rào an toàn có chủ ý: không có nó, một câu chat khéo có thể khiến Naota gửi bất kỳ file nào trên máy chủ ra ngoài, mà tin Zalo thì không thu hồi được.
- **Mỗi lượt gửi một loại**: hoặc toàn ảnh, hoặc toàn file, tối đa 10 file. Trộn lẫn thì Zalo hiện sai kiểu, nên Naota báo lại chứ không tự đoán.
- **Nối nhiều tài khoản Zalo thì Naota hỏi lại** nên gửi bằng tài khoản nào. Gửi nhầm tài khoản là gửi dưới tên người khác, nên chỗ này không được đoán.

Máy chạy Naota cần Node.js 20 trở lên, giống phần kết nối Zalo.

### Vì sao file đi đường khác ảnh

Ảnh tải lên Zalo là có link ngay. File (Excel, PDF, Word, zip, video, cả ảnh `.bmp`) thì khác: Zalo nhận xong mới báo "đã tải lên" qua **kết nối thời gian thực** của tài khoản. Trước đây Naota gửi file bằng một lệnh chạy một lần, không mở kết nối đó, nên lệnh chờ mãi rồi bị cắt ở 120 giây và file không tới (ví dụ một bảng Excel 11 KB treo hai lần, phải đổi sang gửi ảnh). Mở thêm kết nối riêng cũng không được: Zalo chỉ giữ một kết nối Web cho mỗi tài khoản và sẽ đá kết nối đang trực thẻ Hội thoại ra.

Nay file đi qua tool `zalo_send_file` của chính tiến trình MCP đang giữ kết nối:

- Naota chép file vào hộp gửi của phiên Zalo (`.zalo-agent-cli/outbox/` trong thư mục phiên), gọi tool, xong thì xoá bản chép. Tool chỉ nhận file trong hộp gửi đó, nên model có gọi thẳng tool cũng không gửi được file nào khác trên máy chủ.
- **Sau 60 giây mà Zalo chưa xác nhận thì Naota báo lỗi rõ ràng và KHÔNG gửi gì**, kể cả khi xác nhận tới muộn sau đó. Gửi lại là an toàn. Kết nối thời gian thực đang rớt thì báo ngay, không chờ.
- Ảnh (jpg, png, webp, gif) vẫn đi đường cũ.
- Kết nối Zalo còn chạy `naota-zalo` bản cũ (chưa có tool này) thì Naota nhắc cập nhật Naota rồi tắt, bật lại kết nối Zalo, không phải quét QR lại.

Lệnh `naota-zalo msg send-file` trên dòng lệnh, khi không có kết nối thời gian thực, sẽ báo lỗi ngay. Thêm `--listen` thì nó tự mở kết nối cho lượt gửi đó, nhưng chỉ dùng trên máy KHÔNG chạy MCP Zalo, vì kết nối mới sẽ đá MCP ra.

## Tag người, ghi chú, nhắc hẹn và poll

`zalo_send_message` chỉ gửi chữ nên không tag được ai, mà MCP của Zalo cũng không có ghi chú, nhắc hẹn hay poll. Gói `naota.zalo` bù đúng chỗ đó bằng năm tool, bộ não nào cũng gọi được:

- `zalo_group_members` (chỉ đọc): kể thành viên một nhóm (id kèm tên), hoặc tra một người theo tên.
- `zalo_send_mention` (nguy hiểm, cần Toàn quyền): gửi tin vào nhóm và tag đúng người.
- `zalo_create_note` (nguy hiểm, cần Toàn quyền): tạo ghi chú nhóm, ghim được.
- `zalo_create_reminder` (nguy hiểm, cần Toàn quyền): nhắc hẹn hiện ngay trong Zalo, chọn giờ và kiểu lặp (hằng ngày, tuần, tháng).
- `zalo_create_poll` (nguy hiểm, cần Toàn quyền): poll cho nhóm, có chọn nhiều đáp án, ẩn danh, hạn đóng.

Cứ nói trong chat như thường, ví dụ “nhắn nhóm Kinh doanh tag @vuong họp lúc 9h nhé” hay “tạo poll trưa nay ăn gì trong nhóm Lớp Naota”.

Bốn điều nên biết:

- **Tag chỉ cần nói tên.** “@vuong” hay “Hoàng Ngọc Vương” đều được, không kể hoa thường hay dấu. Naota tìm ID Zalo thật trong những người từng nhắn ở nhóm đó, rồi mới tới danh sách thành viên của Zalo. **Trùng tên hay không tìm thấy thì Naota hỏi lại kèm danh sách người có thể đúng**, không đoán, vì tag nhầm thì không rút lại được. Tag cả nhóm (`@All`) chỉ khi bạn bảo rõ.
- **Nhắc hẹn này không phải nhắc hẹn riêng của Naota** (`naota_schedule`): nó hiện trong Zalo nên cả nhóm cùng thấy. Giờ tính theo múi giờ của Naota.
- **Nhóm khoá quyền tạo ghi chú hay poll của thành viên** thì Zalo từ chối, và Naota báo thẳng lý do. Lệnh chạy quá giờ thì Naota nói **chưa rõ đã tạo hay chưa** và dặn xem lại nhóm trước khi thử tiếp, để khỏi ra hai poll.
- **Nối nhiều tài khoản Zalo thì Naota hỏi lại** nên dùng tài khoản nào, giống phần gửi ảnh.

Bot chuyên trách đứng trong nhóm Zalo thì **tự tag người nó đang trả lời**, không cần tool nào ở trên. Xem [Chatbot](25-chatbot.md).

## Chữ đậm, chữ màu và "đang soạn tin"

Bot trả lời trên Zalo cá nhân nay nhắn giống người thật hơn:

- **Chữ đậm, nghiêng, gạch ngang và chữ màu.** Bot viết `**85.000đ**` thì khách thấy chữ đậm, không còn thấy dấu sao. Chữ màu viết `{red:Giảm 50%}`, có `red`, `orange`, `yellow`, `green`, thêm `{big:...}` và `{small:...}` để đổi cỡ chữ. Dòng bắt đầu bằng `- ` thành dấu `•`, tiêu đề thành một dòng đậm. Bot được dặn chỉ nhấn một hai chỗ, như người thật nhắn tin.
- **"Đang soạn tin".** Trong chat riêng, khách thấy dòng "đang soạn tin" khi bot đang viết câu trả lời. Cần naota-zalo 1.9.0 trở lên; bản cũ hơn thì bot vẫn trả lời bình thường, chỉ không có dòng đó. Trong nhóm thì không hiện, vì nhiều tin bot chọn không trả lời.

Tin có định dạng được gửi bằng lệnh `naota-zalo msg send --style`. Lệnh đó lỗi thì tin vẫn đi dưới dạng chữ thường, đã bỏ ký hiệu.

## Dùng trong chat thế nào

Nói tự nhiên là được:

- “Trên Zalo có nhóm Kinh doanh không, tìm giúp anh.”
- “Nhóm Kinh doanh mới nhắn gì, đọc 20 tin cuối.”
- “Zalo có ai nhắn gì mới không?”
- “Nhắn nhóm Kinh doanh: mai 9 giờ sáng họp nhé.”

Khi gửi tin, nên nói rõ tên hay `threadId`, nội dung, và đó là một người hay một nhóm. Kết quả tìm có nhiều cuộc chat trùng tên thì Naota phải hỏi lại chứ không tự đoán. Chỉ có đúng một kết quả khớp thì Naota gửi luôn bằng `zalo_send_message`: không phải bật listener, không cần người nhận nhắn trước, và không dựa vào danh sách theo dõi nào.

## Quyền của kết nối

Kết nối mới mặc định để mức **Toàn quyền** để dùng được `zalo_send_message`.

- **Chỉ xem**: chỉ dùng năm tool đọc.
- **Ghi nháp**: thêm `zalo_mark_read`, vẫn chặn gửi tin.
- **Toàn quyền**: cho gửi tin (`zalo_send_message`, `zalo_send_image`) và các tool tag người, ghi chú, nhắc hẹn, poll.

Đổi quyền trong menu của chip tài khoản ở trang **Kết nối dữ liệu**. Việc nền chạy ở chế độ giới hạn vẫn bị MCP Hub chặn gửi tin, dù tài khoản đang để Toàn quyền.

## Khác gì cách nối Zalo cũ

Cách mới đã bỏ sidecar `listen --webhook`, endpoint `/hook/zalo`, panel “Nghe tin liên tục”, file luật cho từng cuộc chat, và hai plugin `naota_zalo_rule`/`naota_zalo_send`. Không còn chuyện một tiến trình listener tự tắt rồi bật lại connector MCP.

Vì vậy Naota không tự chuyển tin Zalo sang Telegram ở nền. Muốn xem tin thì hỏi Naota; MCP dùng `zalo_get_messages` cho tin đang trong bộ đệm, hoặc `zalo_get_history` cho lịch sử.

## Khi gặp lỗi

- **Không hiện QR**: xem `node --version` phải từ 20 trở lên, và máy vào được npm và GitHub (`codeload.github.com`).
- **QR hết hạn**: đóng cửa sổ kết nối rồi bấm **Nối vào** để lấy mã mới.
- **Không thấy cuộc chat**: thử `zalo_search_threads`; cần tin cũ thì dùng `zalo_get_history` chứ đừng chỉ dùng `zalo_get_messages`.
- **Tool gửi bị chặn**: mở menu chip tài khoản, chuyển quyền sang **Toàn quyền**.
- **Báo phiên đang được dùng ở nơi khác**: đóng Zalo Web, hoặc tiến trình `naota-zalo` (hay `zalo-agent-cli` cũ) khác đang dùng cùng tài khoản, rồi thử lại.
- **Bot im sau khi Naota khởi động lại**: trước đây, nếu Naota tắt không êm (sập, bị dừng cứng khi cập nhật) thì tiến trình `naota-zalo` cũ vẫn sống. Máy chủ mới mở thêm một phiên, thành ra một tài khoản có hai phiên nghe. Zalo chỉ đẩy tin về một phiên nên bot đọc phiên kia và chẳng thấy gì. Nay Naota ghi lại mọi tiến trình MCP nó mở và tự dọn tiến trình sót lại từ lần chạy trước. Bản cũ hơn thì khởi động lại cả máy chủ (hoặc container) là sạch.
- **Muốn đăng nhập lại từ đầu**: xoá connection trên dashboard, rồi kết nối và quét QR lại. Thư mục phiên của connection khác không bị ảnh hưởng.

## Đọc thêm

- Mã nguồn: [Repository `naota-zalo`](https://github.com/vuongtex/naota-zalo).
- Thư viện nói chuyện với Zalo ở bên dưới: [zca-js](https://github.com/RFS-ADRENO/zca-js).
- Cách nối và phân quyền MCP: [Kết nối và phân quyền MCP trong Naota](09-mcp-va-so-lieu.md).
