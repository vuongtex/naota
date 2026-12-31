# Nhật ký cập nhật

***Tiếng Việt** · [English](CHANGELOG.en.md)*

Lịch sử phiên bản NAOTA. Bản mới nhất ở trên cùng. Xem ngay trong app tại mục **Cập nhật** (bấm ô tài khoản dưới đáy thanh bên).

Định dạng: mỗi phiên bản là một khối `## [x.y.z] - ngày`, bên dưới nhóm thay đổi theo `### Thêm mới / Sửa lỗi / Cải thiện / Bảo mật`.

## [1.189.0] - 2026-12-31
### Thêm mới
- **Ô khoá riêng.** Naota cần khoá API hay mật khẩu thì hiện một ô riêng để bạn dán vào. Khoá được mã hoá trên máy chạy Naota, thay hoặc xoá ở trang Kết nối dữ liệu. Naota phải có mật khẩu đăng nhập thì mới cất khoá được.
- **Bộ nghe tiếng Việt chạy ngay trên máy, không cần API key.** Vào trang Plugin, mục Phần mềm trên máy, bấm Cài. Tải khoảng 150 MB. Chỉ nghe tiếng Việt, chép số bằng chữ và không có dấu câu.
- **Naota đang bận thì tin bạn vừa gửi có nút X để thu hồi và nút "Gửi ngay"** để Naota đọc liền.
- **Gửi một câu cho nhiều trợ lý cùng lúc**, ví dụ: "Hỏi Lan và Minh: tuần này nên bán gì?"
- **Chợ ứng dụng: xem "Chi tiết" từng gói trước khi cài**, và có nhóm "Có bản mới" cho những gói cần cập nhật.
- **Trình duyệt có dấu trang**: chia thư mục, có thanh dấu trang, nhập được từ file dấu trang của trình duyệt khác.
- **Trình duyệt cài được tiện ích Chrome.** Naota cho xem tiện ích đó làm được những gì rồi mới cài. Lần đầu phải tải thêm khoảng 300 đến 430 MB, tuỳ máy. Chỉ cài tiện ích bạn tin, vì nó đọc được trang đang đăng nhập.
- **Cài đặt, thẻ Mức dùng có mục "Đoạn chat ngốn nhất"**, bấm vào là mở đoạn chat đó.
- **Xem video ngay trong trang Tài liệu.**
- **Script đọc được tin khách và nhật ký bot.** Muốn đọc sang bộ não khác thì bạn phải tick cho phép, mặc định là tắt.

### Sửa lỗi
- **Model Gemini đã bị Google ngừng thì Naota tự chạy model thay thế.** Bạn không phải chỉnh gì.
- **Giọng đọc và gọi thoại OpenAI không hỏng khi OpenAI ngừng model cũ trong tháng 1 và 2/2027.** Tới ngày ngừng, Naota tự dùng model thay thế. Từ 6/1/2027, giọng đọc OpenAI tốn tiền hơn vì OpenAI tính giá model mới cao hơn.
- **Giọng Edge miễn phí lỡ im thì giọng khác cùng giới đọc tiếp**, một phút sau thử lại giọng bạn chọn.
- **Windows tải được Chromium ở trang Plugin, mục Phần mềm trên máy.** Trước đây báo thiếu Node dù máy đã có.
- **ChatGPT Live báo lỗi 404 thì Naota thử cách khác**, vẫn không được thì chuyển sang đường gọi kế tiếp.
- **Model OpenAI vừa suy nghĩ vừa dùng được công cụ.**
- **Một công cụ khai thiếu không còn làm hỏng cả câu trả lời của Gemini.** Hãng im lặng quá lâu thì Naota thôi chờ.
- **Nói vào ô chat ít bị đổi nhầm chữ thường thành tên sản phẩm**, và giữ đủ con số cùng chữ "không", "đừng", "chưa".
- **Câu trả lời của bot không tới được khách thì có dòng đỏ ghi lý do và chuông báo**, để bạn trả lời tay.
- **Nhân viên đã trả lời khách thì bot vẫn nhường sau khi Naota khởi động lại.**
- **Tin Zalo gửi dở được báo đúng phần nào đã tới**, gửi lại chỉ gửi phần còn thiếu.
- **Trang Chatbot, thẻ Hội thoại hiện "Đã thu hồi" khi khách Zalo thu hồi tin**, và hiện chữ có màu đúng như khách thấy.
- **Album ảnh gửi qua fanpage giữ đúng thứ tự ảnh và chữ.**
- **Chữ mã trong tin Telegram không còn mất khi nằm trong chữ đậm, tiêu đề hay link.**
- **Naota không còn tự gửi kèm file nội bộ của mình** (ghi nhớ, kỹ năng, trợ lý) vào Telegram và Zalo.
- **Khung chat không còn hiện dòng của đoạn chat khác.**
- **Script chạy theo lịch bị hỏng thì báo lý do, báo một lần, chạy lại được thì tự hết báo.**
- **Mục tiêu đã xong không hỏi thêm; việc bị kẹt giao lại được.**

### Cải thiện
- **Đăng nhập lại bằng mã QR ngay trên thẻ kết nối**, giữ nguyên tên và quyền. Quét xong phiên mới thì phiên cũ mới bỏ.
- **Nút dừng, bỏ, gửi khi ghi âm có ở cả nhóm trợ lý, trả lời khách và khung bàn với trợ lý.**
- **Chuông: mở một tin của khách là các tin khác của khách đó cũng thành đã đọc.**
- **Thêm kênh: ô điền hiện ngay dưới kênh bạn chọn.**
- **Bot Zalo biết mình đang ở nhóm nào.**
- **Nhóm trợ lý: nói "làm tiếp" là mở lại việc dang dở.**
- **Naota tự học thì chỉ ghi thêm xuống dưới, không sửa phần bạn đã viết.**
- **Ảnh trong khung chat tải nhẹ hơn.**
- **Điện thoại: tên đoạn chat dễ đọc hơn.**

### Bảo mật
- **Chặn thêm các cách tin của khách có thể khiến AI mở file hay chạy lệnh trên máy bạn.**
- **File chứa khoá riêng bị loại khỏi phần tải về, chia sẻ và sao lưu.**

## [1.188.1] - 2026-12-29
### Sửa lỗi
- **Plugin đọc trang bằng phiên đã lưu không làm trang đó bị đăng xuất nữa.** Có trang đổi phiên mới mỗi lần mở, ví dụ FABi. Trước đây plugin đọc xong mà trang đó còn mở ở mục Trình duyệt thì cả hai cùng mất đăng nhập. Giờ hai bên luôn dùng chung phiên mới nhất.

## [1.188.0] - 2026-12-29
### Sửa lỗi
- **Lưu đăng nhập ở trang Trình duyệt giờ giữ được cả những trang trước đây hay bắt đăng nhập lại.** Có trang không giữ phiên bằng cookie mà cất trong bộ nhớ riêng của trang, ví dụ FABi. Trước đây Naota chỉ lưu cookie, nên trình duyệt tắt rồi mở lại là mất phiên. Đăng nhập đã lưu từ bản cũ thì bạn mở trang đó, đăng nhập và bấm **Lưu đăng nhập** lại một lần.
- **Trang tự hết phiên thì phiên đã lưu không bị ghi đè nữa**, kể cả khi trang chuyển về màn đăng nhập mà không tải lại.

### Cải thiện
- **Plugin đọc được trang cần đăng nhập ngay trên máy chủ**, bằng đúng phiên bạn đã lưu và cho Naota dùng. Trình duyệt này mở ngầm, đọc xong tự tắt. Hết phiên thì thẻ ở trang Phiên đăng nhập báo đã đăng xuất.

## [1.187.0] - 2026-12-29
### Sửa lỗi
- **Đổi luật cho bot là có tác dụng ngay, kể cả với khách đang nhắn dở.** Trước đây có bộ não AI vẫn trả lời theo luật cũ. Bạn đổi luật hay tài liệu đúng lúc bot đang soạn thì bot soạn lại theo bản mới.
- **Bot tính tiền đúng từng đồng.** Naota tự cộng, nhân, trừ giảm giá và phí giao, không để AI cộng nhẩm. Tổng tiền không rõ từ đâu ra thì bot không gửi, khách nhận câu "em hỏi lại cho chắc" còn bạn nhận chuông báo. Bot ở mức Toàn quyền thì chỉ soạn lại một lần rồi vẫn gửi.
- **Giao cho bot cả thư mục tài liệu thì bot đọc được hết**, gồm thư mục con, file thêm sau, Word, Excel, PDF.
- **Quét cả thư mục, bot bỏ qua file nội bộ**: tên có chữ "nội bộ", "giá nhập", "giá vốn", hoặc file bạn ghi `noi_bo: true`. File bạn chọn đích danh cho bot thì bot vẫn đọc.
- **Xoá một kết nối không còn làm kết nối tên gần giống mất đăng nhập.** Trước đây xoá "shop" thì "shop-2" cũng mất khoá.
- **Chuông: tin đã đọc không hiện lại là chưa đọc**, đọc ở máy này thì máy khác cũng hết báo.
- **Chuông: cùng một lỗi lặp lại thì gộp vào một thẻ.** Tin khách cần gặp người và câu hỏi chờ bạn trả lời không bao giờ bị gộp.
- **Nói vào ô chat không còn mất lời khi rớt mạng, máy chủ lỗi hay lỡ tải lại trang.** Lời được giữ trên máy bạn tối đa 24 giờ, có mạng lại thì chữ tự hiện vào ô nhập, không tự gửi đi.
- **Trang Trình duyệt không còn tự trôi thêm nhiều giây sau khi bạn ngừng lăn chuột.**
- **Windows không còn nhận nhầm file mở Naota là virus rồi xoá mất.**
- **Từ lần cập nhật sau bản này, bấm Cập nhật trên Windows không còn bật cửa sổ đen.** Riêng lần lên 1.187.0 vẫn có thể hiện, vì bản cũ đang làm việc đó. Hai mục dưới đây cũng áp dụng từ lần sau.
- **Mất điện giữa lúc cập nhật không còn làm kẹt nút Cập nhật.** Naota tự dọn phần dở dang và giữ nguyên chỗ bạn đã tự sửa.
- **Mất điện lúc bản mới chưa kiểm xong, hoặc lúc đang quay về bản cũ, thì lần mở sau Naota tự làm nốt.** Bản mới chạy được thì giữ, không chạy được thì về bản cũ. Hiện chỉ có trên Windows.

### Cải thiện
- **Bot fanpage gửi nhiều ảnh thì ảnh tới trong một tin**, chú thích nằm ngay sau. Facebook không nhận thì bot gửi từng ảnh như trước.
- **Nhãn bạn đặt bên Zalo tự thành thẻ trong Hộp thư.** Hiện mới một chiều: thẻ gắn trong Hộp thư chưa ghi ngược sang Zalo.
- **Trang Trò chuyện tải nhẹ hơn**: ảnh nặng hiện bản nhỏ, bấm vào vẫn mở ảnh gốc.
- **Tin nhắn cũ hiện cả ngày**, không chỉ có giờ.
- **Video xem được ngay trong khung chat.**
- **Trang Trình duyệt mượt hơn khi Naota chạy trên máy chủ ở xa.**
- **Model OpenAI mặc định giờ là `gpt-6-luna`.** OpenAI sẽ tắt `gpt-4o`, `gpt-4o-mini`, `gpt-4.1` và `gpt-4.1-mini` ngày 14/1/2027. Model mới rẻ hơn `gpt-4o-mini`, vẫn xem được ảnh và dùng được công cụ.
- **Bạn đang chọn một model sắp bị tắt thì không phải làm gì.** Naota vẫn dùng model đó tới hết ngày 13/1/2027, sau đó tự dùng `gpt-6-luna`. Lựa chọn bạn đã lưu được giữ nguyên, model khác không bị đụng tới.
- Model `o3-mini` đã bị OpenAI tắt từ tháng 10, ai còn chọn nó thì Naota dùng `gpt-6-luna` ngay từ bản này.

## [1.186.0] - 2026-12-25
### Cải thiện
- **Một tên gọi duy nhất: Trợ lý.** Menu ghi "Trợ lý" mà bên trong lại ghi "Cộng sự", nay chỗ nào cũng là "Trợ lý". Chỉ đổi chữ, trợ lý và hội thoại của bạn giữ nguyên.

## [1.185.0] - 2026-12-25
### Cải thiện
- **Terminal, Plugin và Tích hợp nằm ngay trên menu bên trái**, không phải mở Nâng cao nữa. Terminal đứng cạnh Trình duyệt, Plugin và Tích hợp nằm trong nhóm Kết nối. Các mục khác giữ nguyên chỗ.

## [1.184.0] - 2026-12-24
### Cải thiện
- **Tên nút và tên trang trở lại như trước ngày 22/12.** Nói chuyện về lại **Trò chuyện**, Lướt web về **Trình duyệt**, Tuỳ chỉnh về **Cài đặt**, Con số về **Thống kê**, Trễ hạn về **Quá hạn**, Có gì mới về **Cập nhật**. Các nút và câu ngắn khác cũng vậy.
- Sách hướng dẫn và các câu báo gọi đúng tên nút trên màn hình. Cách Naota chạy không đổi.

## [1.183.0] - 2026-12-24
### Sửa lỗi
- **Bot không còn tự dưng im khi đang chốt đơn.** Trước đây bot viết xong câu trả lời, kèm ảnh, mà có dấu "báo chủ" thì Naota giữ lại hết, khách không nhận được gì. Giờ câu cho khách luôn được gửi, phần nhắn cho chủ vẫn vào chuông.
- **Bot chưa có câu trả lời thì nhắn khách một câu giữ chỗ**, ví dụ "Em hỏi lại cho chắc rồi trả lời mình ngay nha", rồi báo bạn. Sửa câu này ở **Chatbot**, sửa bot, ô **Câu bot nhắn khi cần hỏi lại shop**.
- **Chế độ "bot im, chỉ báo tôi" giờ mặc định tắt**, kể cả bot để tự lo hết. Ai cần thì tự bật trên từng bot.
- Câu trả lời lỡ có đường dẫn thư mục máy chủ thì chỉ bỏ dòng đó, phần còn lại vẫn tới khách.

## [1.182.0] - 2026-12-24
### Sửa lỗi
- **Bot đang tắt mà khách vẫn nhắn thì chuông báo ngay.** Trước đây lỡ tắt bot Messenger hay Instagram thì tin khách trôi qua mà không ai biết. Giờ Naota reo chuông ở tin đầu tiên, và nhắc lại sau mỗi 12 giờ nếu bot vẫn tắt. Bot tắt thì vẫn không trả lời khách.

## [1.181.0] - 2026-12-24
### Thêm mới
- **Bot không nói "còn hàng" khi POS vừa báo hết.** Trang Chatbot có ô mới **Kiểm tồn kho trước khi gửi** trên từng bot. Bật lên thì khi bot tra POS thấy món còn 0 mà câu trả lời vẫn nói "còn hàng", "có sẵn" hay "còn size M", câu đó không tới khách: nó nằm thành bản nháp trong Hộp thư, chuông báo tên món.
- Không tốn thêm lượt model, không tự gọi POS: Naota chỉ đọc số tồn mà bot vừa tra. Bot không tra POS thì trả lời như cũ. Mặc định tắt.

## [1.180.0] - 2026-12-24
### Bảo mật
- **Ảnh từ trang web ngoài trong chat giờ chờ bạn bấm mới tải.** Trước đây ảnh tự tải ngay khi hiện ra, nên một trang web, email hay tin khách mà AI đọc có thể dụ nó viết một địa chỉ ảnh kèm chữ trong cuộc chat, và máy bạn gửi chữ đó đi mà không ai hay. Giờ ảnh từ trang lạ hiện thành nút ghi rõ tên trang. Bấm một lần là ảnh hiện, và ảnh từ trang đó tự hiện trên máy này về sau.
- **Địa chỉ ảnh kèm nhiều dữ liệu thì lần nào cũng hỏi**, kể cả trang đã cho phép, và không được nhớ.
- Ảnh trong bộ não và ảnh bạn gửi vẫn hiện ngay như cũ. Ảnh từ trang ngoài không còn cho trang đó biết bạn đang xem từ đâu.

## [1.179.0] - 2026-12-24
### Sửa lỗi
- **Bộ não trên 2.000 ghi chú giờ hiện đúng số thật.** Trước đây đồ thị chỉ đọc 2.000 ghi chú đầu theo thứ tự thư mục, phần còn lại mất luôn cùng liên kết, ô chọn bộ não ghi "2000+". Giờ NAOTA đọc hết (tới 50.000 ghi chú) và ô chọn bộ não ghi đúng số.
- **Đồ thị vẽ những ghi chú nhiều liên kết nhất**, dù nằm ở thư mục nào, để máy yếu vẫn mượt. Dòng số trên đồ thị ghi rõ đã vẽ bao nhiêu trên tổng số, ví dụ "2000/5400 node".
- Ghi chú mới viết vẫn hiện ngay và cộng vào tổng. Ghi chú cũ chưa được vẽ mà bạn sửa thì không chen vào giữa chừng, để số không bị đếm hai lần.

## [1.177.0] - 2026-12-23
### Thêm mới
- **Hoàn tác cả khi dùng Claude Code, Codex, Grok hay Antigravity**, trong chat có ghim thư mục. Câu trả lời có thể chờ thêm tối đa 5 giây. Thư mục quá nặng thì NAOTA báo là không hoàn tác được.

### Sửa lỗi
- **Logo của Gmail, Slack, n8n, Shopify và các hãng khác về đúng hình quen thuộc.**
- **Ghi chú đang mở không ghi đè phần Naota hay máy khác vừa sửa.** NAOTA hỏi bạn giữ bản nào. Lấy bản mới thì chữ của bạn được cất trong thư mục ban-cat-rieng.
- **Hẹn "mỗi ngày lúc 7 giờ sáng" chạy đúng 7 giờ sáng**, không còn thành 7 tiếng một lần. Thiếu sáng hay tối thì NAOTA hỏi lại.
- **Bạn nhận cuộc chat lúc bot đang soạn thì bot bỏ câu đó.**
- **Nhân viên trả lời một câu ngắn thì bot biết để nhường.**
- **Đổi bot trực không được thì bot cũ vẫn trực.**
- **Trợ lý, quy trình có file hỏng thì NAOTA báo lỗi**, không ghi đè lên.
- **Lùi bài học tự học được nhiều lần**, không đụng phần bạn đang sửa.
- **Tài liệu đính vào trợ lý không bị dọn mất.**
- **Trang Tài liệu trên điện thoại hiện đủ tên file.**

### Cải thiện
- **Chữ ở nút thêm file ngắn gọn hơn** và nói đúng việc: gắn file vào tin nhắn.
- **Bảng Sức khoẻ nói rõ khi không đọc được dữ liệu**, không báo là ổn nữa.

### Bảo mật
- **Bot không gửi ảnh của khách này cho khách khác.**
- **Trang Cài đặt luôn che khoá đã lưu.** Lưu lại không làm mất khoá.
- **Tìm và sửa file không làm lộ khoá bí mật.**
- **Ghi chú chia sẻ chỉ cho xem ảnh có trong bài.**
- **Tên nhóm hay tên người lạ chỉ được AI xem là tên, không phải lệnh.**

## [1.176.0] - 2026-12-23
### Sửa lỗi
- **Lời nhắc, việc của tôi, việc lặp và chuông báo không mất vì một file hỏng nữa.** File hỏng được cất riêng, NAOTA không ghi đè lên. Danh sách kết nối và link chia sẻ hỏng thì chuông báo cho bạn biết.
- **Bot Telegram trả lời cả tin khách gửi lúc máy đang tắt**, nếu tin chưa quá 1 giờ. Tin cũ hơn nằm trong Hộp thư để bạn xem.
- **Xoá một kết nối không đụng tới đăng nhập của kết nối tên gần giống.**
- **Trong nhóm nhân viên, chỉ câu trả lời đúng tin bot hỏi mới được chuyển cho khách.** Câu tán gẫu không bị gửi nhầm nữa. Nhân viên bấm Trả lời vào tin đó, hoặc ghi mã # có trong tin.
- **Câu nhân viên trả lời giờ cũng được kiểm giá** như mọi câu khác. Có giá lạ thì thành bản nháp chờ bạn.
- **Khách nhắn lại vào chat bạn đã nhận thì hiện ở mục Cần bạn.** Vì vậy số ở mục này có thể tăng.
- **Việc lặp bị lỗi 3 lần liền thì tự dừng và báo**, không chạy lại liên tục.
- **Sao lưu GitHub không làm mất ghi chú khi hai máy cùng sửa.** Bản của máy kia được giữ thành file có chữ conflict-remote trong tên. Sao lưu không thành công thì NAOTA nói rõ lý do.
- **Cập nhật hỏng giữa chừng thì bản cũ luôn chạy lại.**
- **Tự học không bỏ mất tin của lượt bị lỗi**, lượt sau đọc lại.
- **Tạo kỹ năng, quy trình hay thư mục trùng tên thì NAOTA báo trước**, không ghi đè lên cái cũ.
- **Chữ đang gõ dở không mất** khi mạng rớt, khi mở chat khác hay đổi trang.
- **Claude nối bằng khoá API trả lời câu dài không bị cắt.** Câu dài hơn thì lượt đó tốn nhiều hơn một chút.
- Và nhiều lỗi nhỏ ở Văn phòng, Kho, Kanban, bản đồ ghi chú, Telegram và lệnh naota.

### Cải thiện
- **Tìm chat bằng chữ không dấu.** Gõ "hop dong" là ra "hợp đồng". Gõ nhiều từ thì ra chat có đủ các từ đó. Máy có rất nhiều chat thì phần này chưa bật, để khởi động không bị chậm.
- **Đổi tên một cuộc chat không còn đẩy nó lên đầu danh sách.**
- **Nhóm trợ lý ở mức cần duyệt chỉ hỏi khi định làm thật**, xem số liệu thì chạy luôn.

### Bảo mật
- **Xoá hẳn một khách thì xoá sạch cả những chỗ có chép lại lời của khách đó**: câu hỏi nội bộ, lịch sử bot, nhật ký ngày, chuông báo. Ảnh và lời của khách khác giữ nguyên.
- **Khoá API chỉ làm được đúng phần bạn cho.** Khoá tạo với phần ghi sai thì bị từ chối. Khoá cũ vẫn dùng như trước.
- **Bật một plugin cần chính bạn đăng nhập**, giống lúc cài.
- **Khoá của nhà cung cấp không còn hiện trong câu báo lỗi** ở trang Models.
- **Lệnh đăng nhập và tải về chạy riêng, không thấy khoá của NAOTA.**

## [1.175.0] - 2026-12-23
### Sửa lỗi
- **Đổi tên nhóm Zalo ngay trong NAOTA giờ đổi thật**, cả nhóm bên Zalo đều thấy tên mới. Danh sách tên gợi nhớ của bạn bè cũng lấy được đúng.
- **Nút "Quay lại mốc này" khi viết mã không còn làm mất file.** NAOTA cất tình trạng hiện tại trước rồi mới trả lại. File nào không trả lại an toàn được thì để yên, kèm tên và lý do. File đang được chương trình khác mở vẫn dùng tiếp được, còn cơ sở dữ liệu đang chạy thì NAOTA không đụng vào và nói rõ lý do.
- **NAOTA không sửa nhầm chỗ trong file nữa.** Đoạn cần sửa không khớp đúng thì NAOTA dừng lại và chỉ ra đoạn gần giống nhất, thay vì đoán.
- **Nút Xoá cuộc chat Zalo giờ xoá thật bên Zalo.** NAOTA vẫn hỏi lại trước khi xoá. Chỗ nào Zalo chưa cho xoá thì NAOTA nói rõ lý do và nên làm gì.
- **Đọc lại tin và ảnh trong nhóm Zalo chạy được trở lại.** Zalo đổi cách lấy tin nên lệnh này hỏng một thời gian. Tin nhóm đọc được tính từ lúc bạn nối Zalo ở đây; tin trước đó Zalo không cho lấy, và NAOTA nói rõ khi có thể còn thiếu.
- **Nhóm Zalo vừa vào giờ hiện đúng tên**, không còn là một dãy số cho tới lần khởi động sau.
- **Bấm từ chối lúc quét mã QR đăng nhập Zalo thì dừng ngay**, không đứng chờ nữa. Máy tắt ngang vì mất điện cũng không làm hỏng danh sách tài khoản đã đăng nhập.

### Cải thiện
- **Bản Docker (VPS) nhẹ hơn khoảng một phần ba, và đọc kỹ dòng này trước khi bấm Cập nhật.** Claude Code không còn nằm sẵn bên trong: lần đầu bật lại, NAOTA tự tải nó từ nguồn chính thức của Anthropic, mất vài phút, cần khoảng 800 MB trống trên ổ đĩa. Máy chủ phải ra được `registry.npmjs.org` hoặc `downloads.claude.ai`; cả hai đều bị chặn thì Claude chưa dùng được cho tới khi bạn mở mạng, hoặc làm theo hướng dẫn trên thẻ Claude Code ở trang Chọn Models. Đăng nhập Claude của bạn vẫn giữ nguyên.
- **Việc hẹn giờ không bị mất trong lúc đợi Claude.** Nhắc việc, việc Kanban và vòng lặp cần Claude thì lùi lại rồi tự chạy khi cài xong, mỗi việc một lần, và NAOTA báo bạn một lần. Việc không dùng Claude chạy đúng giờ như thường.
- **Gói trong Kho có giấy phép riêng thì NAOTA cho bạn đọc điều khoản và tick đồng ý trước khi cài**, rồi tải thẳng từ nguồn của tác giả.
- **Nghe thử giọng ChatGPT Live bằng chính gói ChatGPT của bạn.** Lần nghe đầu của mỗi giọng, ChatGPT đọc một câu ngắn và tính vào gói như một cuộc gọi rất ngắn. Trình duyệt giữ lại câu đó nên nghe lại không tốn nữa. Chưa đăng nhập ChatGPT hay hết lượt thì NAOTA nói rõ.
- **NAOTA tự học theo từng bước nhỏ hơn.** Mỗi vòng, NAOTA thử lần lượt tối đa ba cách sửa, mỗi lần chỉ sửa một chỗ, cách nào điểm cao hơn mới giữ. Trước đây NAOTA viết hai bản rồi trộn lại. Kết quả các lần cũ vẫn xem được.
- **Đặt hàng qua gói TTS Dropship chạy được cả khi bạn chat bằng Grok Build.**
- **Mức quyền hiện trên trang Kết nối dữ liệu luôn đúng với mức NAOTA thật sự cho phép.** Kết nối nào chưa có mức quyền thì theo mức mặc định của dịch vụ đó, thường là Chỉ xem. Nếu sau khi cập nhật một việc báo không được ghi, bạn mở trang Kết nối dữ liệu, bấm tên tài khoản, chọn Sửa quyền.
- **Công cụ Zalo lên bản 1.13.2.** Zalo đang đăng nhập vẫn giữ nguyên, không phải quét mã lại.

### Bảo mật
- **Chặn thêm nhiều lệnh nguy hiểm khi viết mã**, như xoá sạch ổ đĩa hay thư mục hệ thống, trên cả Windows, Mac và Linux.
- **Chỉ có người bấm nút Cập nhật mới đưa được bản mới vào máy.** Việc hẹn giờ, việc Kanban hay trợ lý chỉ báo có bản mới và chỉ bạn bấm ở đâu, không tự cập nhật được nữa.

## [1.174.1] - 2026-12-23
### Bảo mật
- **Kết nối Gmail ở mức Viết nháp không còn gửi được thư thật.** Gửi, trả lời, chuyển tiếp, bỏ vào thùng rác và báo thư rác giờ chỉ chạy ở mức Được làm hết. Chữ giới thiệu trên thẻ Gmail cũng được viết lại cho đúng.
- **Google Ads ở mức Chỉ xem không còn đổi được từ khoá phủ định.** Tool nào Google thêm về sau, NAOTA cũng xếp vào mức Được làm hết cho tới khi kiểm xong.
- **Google Keep, Search Console, NotebookLM, Google Sheets và Google Workspace được rà lại từng tool** theo danh sách của chính bên làm ra. Xóa trang khỏi Search Console, thay cả danh sách trong Keep, đăng Google Form và hẹn giờ Apps Script giờ phải ở mức Được làm hết.
- **Tool mà NAOTA chưa biết thì không còn được coi là chỉ đọc.** Kết nối nào cũng vậy, kể cả kết nối bạn tự thêm.
- **Tool có chữ gửi, trả lời, xóa, trả tiền, đăng bài... trong tên luôn cần mức Được làm hết**, trừ khi NAOTA đã kiểm đúng tool đó.
- **Slack, WhatsApp, Discord, Lark và bot Zalo của riêng bạn chặn người lạ ngay từ cửa.** Người chưa được bạn cho phép thì lệnh, tệp và ghi âm của họ không được đọc tới, họ chỉ nhận mã để bạn duyệt.
- **Mỗi cuộc chat luôn có thư mục riêng của nó.** Xóa một cuộc chat không thể đụng tới dữ liệu khác của NAOTA.
- **Bot khách chạy bằng Grok Build chỉ trả lời bằng chữ**, trừ bot bạn đã mở Toàn quyền. Ở các mức còn lại, Grok không mở được file, không chạy lệnh, không lên web trên máy bạn.
- **Grok trên máy quá cũ thì bot tự chuyển sang model khác đã kết nối**, và báo vào hộp thư để bạn cập nhật Grok. Không có model nào khác thì khách chưa nhận được câu trả lời.
- **Xem thử trang HTML chỉ lấy ảnh, tiếng, kiểu chữ, CSS và JS** ở cùng thư mục lớn với trang hoặc trong thư mục attachments. Trang do người khác gửi tới thì không lấy được tệp nào của bạn. Thiếu tệp nào, có một dòng nói rõ ngay phía trên. Link chia sẻ của trang nằm trong inbox hay memory cũng theo luật này: trang của bạn thì chuyển sang thư mục khác rồi chia sẻ lại.

### Cải thiện
- **Lúc bị chặn quyền, NAOTA chỉ đúng chỗ để mở:** trang Kết nối dữ liệu, bấm vào tên tài khoản, chọn Sửa quyền.

### Bạn có thể phải bấm một lần
- **Muốn NAOTA gửi thư Gmail thật**: nâng kết nối Gmail lên Được làm hết. Muốn NAOTA sửa từ khoá phủ định Google Ads cũng vậy.
- **Kết nối bạn tự thêm đang ở mức Chỉ xem mà không đọc được dữ liệu nữa**: nâng lên Viết nháp. Việc nền hay bot khách đang ở mức Chỉ đọc mà cần dữ liệu từ kết nối đó thì nâng mức của việc hay bot ấy.
- **Kết nối cài từ Kho mà báo thiếu quyền đọc**: vào Kho, cập nhật gói đó lên bản mới trước. Vẫn thiếu thì mới nâng mức quyền.

## [1.174.0] - 2026-12-22
### Thêm mới
- **Tự bật tắt từng luật có sẵn của bot.** Trong ô sửa bot có mục mới "Luật bot luôn theo": trả lời theo tiếng của khách, không xen chuyện riêng trên Zalo cá nhân, không xen chuyện phiếm trong nhóm, báo bạn khi khách cần người thật, gửi ảnh, chia tin ngắn, thả cảm xúc... Mặc định luật nào cũng bật, bot cũ chạy y như trước.
- **Tắt luật nào, NAOTA hỏi lại và nói rõ rủi ro.** Luật đã tắt có nhãn "Đã tắt", thẻ bot ngoài danh sách cũng ghi bao nhiêu luật đang tắt.
- **Câu "em là trợ lý AI" khi khách hỏi "người thật hay máy" luôn bật, không tắt được**, vì luật Việt Nam bắt bên làm phần mềm phải cho khách biết đang nói với máy. Bạn được viết lại câu cho hợp giọng shop, có nút "Dùng câu mẫu" để quay về câu cũ.

### Sửa lỗi
- **Câu tự viết mà làm mất ý "đây là AI" thì không lưu được**, NAOTA nói rõ vì sao. Câu cũ đã lưu mà thiếu ý đó thì bot tự dùng câu mẫu.
- **Vài chữ tiếng Đức trên các nút chung** (Lưu, Hủy, Đóng, Xóa, Sửa) được sửa cho tự nhiên hơn.

## [1.173.0] - 2026-12-22
### Cải thiện
- **Mã được viết lại cho gọn và dễ bảo trì hơn**: máy chủ, giao diện, plugin, kỹ năng hệ thống, tài liệu và bộ kiểm. Bạn dùng y như cũ.
- **Chữ trên màn hình được viết lại cho dễ đọc hơn**, cả tiếng Việt lẫn tiếng Anh. Nút nào vẫn nằm đúng chỗ đó, làm đúng việc đó.
- **Nút Cập nhật chịu được việc kho mã chuyển nhà sau này.** Nếu lịch sử kho mã được làm lại từ đầu, máy của bạn vẫn nhận bản mới như thường, không phải cài lại.

## [1.172.0] - 2026-12-22
### Cải thiện
- **Mã được viết lại cho gọn và dễ bảo trì hơn**: máy chủ, giao diện, plugin, bộ kiểm, tài liệu và công cụ. Bạn dùng y như cũ, không nút hay chữ nào đổi.

## [1.171.0] - 2026-12-22
### Cải thiện
- **Mã được viết lại cho gọn và dễ bảo trì hơn**: plugin, kỹ năng hệ thống, bộ cài, bộ kiểm và công cụ dòng lệnh. Bạn dùng y như cũ.
- **Chữ trên giao diện rõ hơn.** Hơn một nghìn câu ngắn được viết lại. Hai nút cùng làm một việc (kết nối kênh mới) giờ cùng một tên, thông báo việc chạy nền xong nói đúng như thẻ của nó.

### Sửa lỗi
- **Tự khởi động trên Mac không còn ghi hỏng file cài đặt** khi đường dẫn có dấu `&`, `<` hay `>` và máy dùng bash bản mới.

### Bảo mật
- **File bí mật được chặn chặt hơn.** Ảnh Docker không mang theo bất kỳ kho dữ liệu SQLite nào trong thư mục máy chủ, và công cụ dòng lệnh `naota` tạo file cấu hình chỉ chủ máy đọc được ngay từ đầu.

## [1.170.0] - 2026-12-22
### Cải thiện
- **Mã được viết lại cho gọn và dễ bảo trì hơn**: máy chủ, giao diện, plugin, tài liệu, bộ kiểm và script cài đặt. Bạn dùng y như cũ. Không đổi tên nút hay khung nào, nên file `theme.css` tự làm vẫn chạy như trước.
- **Chữ trên giao diện rõ hơn.** Nhiều câu được viết lại cho dễ hiểu, tên trang bị gọi sai đã sửa, câu cảnh báo vẫn giữ giọng chắc chắn.

### Sửa lỗi
- **Cài đặt và cập nhật gọn hơn.** Bộ cài Windows chạy được khi thư mục hay tên người dùng có dấu `[ ]`, và chạy được với PowerShell 7. Khi bấm Cập nhật, file hệ thống cũ mà bản mới không còn dùng được dời vào thùng rác của bộ não; file bạn đã tự sửa thì giữ nguyên.
- **Trả lời tay trong Hộp thư chat không còn kẹt ở "đang soạn".** Kèm hai lỗi nhỏ: khung canary lúc duyệt một bản sửa kỹ năng không còn hiện đôi khi tải lại, và tên tab kênh đọc đúng với trình đọc màn hình.

## [1.169.0] - 2026-12-22
### Thêm mới
- **Bot không báo sai giá cho khách.** Trang Chatbot có ô mới **Kiểm giá trước khi gửi** (tắt sẵn). Bật lên thì mỗi số tiền bot định nói (450.000đ, 450k, 1tr2...) được so với tài liệu, bảng giá, kết quả POS và tin nhắn trước đó.
- Số nào không tìm thấy thì câu trả lời **không gửi cho khách**: nó nằm thành bản nháp trong Hộp thư để bạn sửa hoặc bấm gửi, chuông báo rõ số tiền bị nghi. Tính ra từ số lượng nhân giá, cộng phí ship vẫn coi là đúng.
- Không tốn thêm lượt model.

## [1.168.0] - 2026-12-22
### Cải thiện
- **Tên bên trong giao diện được đặt lại cho gọn và dễ bảo trì.** Hơn 3.000 tên dùng để tô màu và sắp xếp các nút, bảng, hộp thoại đã được đặt lại. Màn hình nhìn và bấm y hệt bản trước, ở cả nền sáng, nền tối và trên điện thoại.
- Ai đã tự làm file `theme.css` riêng để đổi giao diện: phần đổi màu bằng biến (dòng `:root{--...}`) vẫn chạy như cũ. Phần nào nhắm thẳng vào tên của từng nút hay từng khung thì cần sửa lại theo tên mới.

## [1.166.0] - 2026-12-22
### Sửa lỗi
- **Không tốn thêm lượt model khi lỗi là do câu trả lời quá lớn.** Khi nhà cung cấp hay cổng trung gian báo câu TRẢ LỜI quá lớn (ví dụ "response payload too large"), Naota từng hiểu nhầm là ảnh gửi đi quá nặng, nên thu nhỏ ảnh rồi gửi lại, tốn một lượt mà vẫn lỗi y như cũ. Giờ lỗi về câu trả lời không còn làm thu nhỏ ảnh. Lỗi về yêu cầu gửi đi quá lớn vẫn được thu nhỏ ảnh và thử lại như trước.

## [1.165.0] - 2026-12-22
### Bảo mật
- **Lỗi của kết nối (MCP) không còn làm lộ khoá.** Khi một kết nối như POS, quảng cáo hay GitHub báo lỗi, chữ lỗi có thể chứa API key, token hay mật khẩu. Trước đây chữ đó đi nguyên vẹn tới AI, trang Kết nối và nhật ký máy chủ. Giờ khoá được che trước khi chữ lỗi đi đâu, và che trước khi cắt ngắn nên nửa khoá ở chỗ cắt cũng không lọt.
- Lỗi vẫn giữ đủ mã lỗi và lý do (ví dụ "HTTP 401: Invalid API key") để biết phải sửa gì.

## [1.164.0] - 2026-12-22
### Thêm mới
- **Tạo theo dõi trang web ngay trên trang Việc cần làm, có chọn đăng nhập.** Ở trang **Việc cần làm**, mục **Lặp lại**, bấm nút **Theo dõi trang web**. Dán địa chỉ trang, chọn khi nào cần báo, rồi bấm **Bắt đầu theo dõi**. Trước đây phải nhờ trong chat mới tạo được.
- Trang phải đăng nhập mới xem được thì chọn tài khoản ở ô **Đăng nhập**. Ô này chỉ hiện các tài khoản trong Kho đăng nhập mà bạn cho Naota dùng.

### Sửa lỗi
- **Con trỏ bàn tay hiện đúng khi rê chuột lên link file trong chat.** Trước đây link tới file vẫn hiện con trỏ thường, nhìn không biết là bấm được.
- **Máy Windows có cài proxy không còn bị khởi động lại Naota nhầm.** Trước đây trên máy dùng proxy, Naota tưởng máy chủ chưa chạy nên khởi động lại, hoặc bắt chờ cả phút khi mở. Giờ Naota hỏi thẳng máy chủ trên chính máy, không đi qua proxy.
- **Chạy migrate-brain.bat không còn để lại file rác.** Trước đây công cụ chuyển bộ não cũ sang cấu trúc mới để lại hai file lạ tên `agents` và `workflows` trong thư mục Naota, và mất mấy dòng báo tiến độ. Giờ thư mục sạch và hiện đủ từng bước.

### Cải thiện
- **Chữ trên giao diện tiếng Việt và tiếng Anh được rà lại.** Lời hướng dẫn gọi đúng tên nút trên màn hình, các câu sai nghĩa đã được sửa.
- Bên trong Naota được sắp xếp lại cho nhẹ và dễ bảo trì. Cách dùng không đổi.

## [1.163.0] - 2026-12-22
### Sửa lỗi
- **Mở tab Code (terminal) không còn làm đứng cả Naota.** Trước đây, gặp đúng lúc máy đang bận, bấm mở terminal có thể làm server ngừng trả lời hẳn: trang không tải, bot không trả lời khách, chỉ khởi động lại mới hết. Giờ terminal mở theo cách không thể kẹt, và nếu máy chậm thì chỉ người mở terminal phải chờ, mọi việc khác vẫn chạy.
- Ctrl-C, phím Tab, màu và các chương trình toàn màn hình trong terminal vẫn chạy như cũ.
- Shell không khởi động được thì terminal báo một dòng ngắn dễ hiểu thay vì một đoạn lỗi dài.

## [1.162.0] - 2026-12-22
### Sửa lỗi
- **Bot tìm đúng sản phẩm trong bảng giá dài.** Trước đây tài liệu dán thành một đoạn dài (danh mục sản phẩm, bảng giá chép từ nơi khác) chỉ có phần đầu tới được bot, nên khách hỏi món ở cuối danh sách thì bot nói chưa có thông tin. Giờ bot đọc đúng chỗ có món khách hỏi, kèm giá và điều kiện ngay bên cạnh.
- **Mã sản phẩm không bị chữ "giá" lấn át.** Bảng giá lặp chữ "giá" ở mọi dòng từng đẩy dòng có đúng mã khách hỏi ra ngoài, rồi bot trả lời là không có. Giờ đoạn khớp thật luôn được xét trước.
- Khi bot tự tra tài liệu, kết quả cũng hiện đúng dòng khớp thay vì phần đầu tài liệu.

## [1.161.0] - 2026-12-21
### Bảo mật
- **Bot nói thật mình là trợ lý AI.** Tin đầu tiên của một cuộc chat mới có thêm một câu ngắn, ví dụ "Dạ em là trợ lý AI của shop, cần gặp trực tiếp chủ shop thì cứ nhắn em nhé". Khách hỏi "bạn là người thật hay máy" thì bot luôn nói thật. Đúng cho mọi kênh: Zalo, Telegram, Facebook, Instagram, web. Vì Luật Trí tuệ nhân tạo 134/2025 (điều 11) và Nghị định 356/2025 bắt người dùng phải biết mình đang nói chuyện với AI.
- Câu này bật sẵn, sửa được trong phần **Báo khách đây là trợ lý AI** khi chỉnh bot. Tắt đi thì Naota hiện cảnh báo luật đang yêu cầu.
- **Ảnh AI luôn giữ dấu nguồn gốc.** Nút xoá dấu C2PA đã bỏ, máy nào từng bật thì coi như tắt. Ảnh đã có dấu C2PA thì Naota không đóng thêm nhãn của mình, để dấu không bị hỏng. Ảnh chưa có dấu thì Naota ghi thêm dòng "ảnh do AI tạo" vào trong tệp. Vì Luật 134/2025 (điều 7 và 11) cấm xoá dấu nhận biết nội dung AI.
- **Xoá hẳn một khách khi họ yêu cầu.** Mở cuộc chat, bảng Thông tin có nút **Xoá hẳn khách này**: xoá mọi cuộc chat với người đó, hồ sơ máy tự lập (tên, số điện thoại, địa chỉ, email, ghi chú), ảnh và tệp họ gửi. Hộp hỏi lại nói rõ không lấy lại được. Vì Luật Bảo vệ dữ liệu cá nhân 91/2025 cho khách quyền đòi xoá thông tin của mình.
- Khi chỉnh bot có thêm ô **Link chính sách bảo vệ thông tin**. Điền link thì câu giới thiệu kèm link đó, và khách hỏi về thông tin cá nhân thì bot gửi link.
- Tab Thống kê trang Chatbot có thêm ô **Tự xoá hội thoại cũ**: chọn 30, 90, 180 hoặc 365 ngày. Mặc định là Không tự xoá. Cuộc chat đã ghim được giữ lại.
- **Tin quảng cáo Naota tự gửi đi theo đúng giới hạn.** Chỉ gửi từ 7 giờ sáng tới 22 giờ, mỗi người nhận tối đa 3 tin quảng cáo một ngày, đầu tin có chữ "[QC]". Ngoài giờ thì tin chờ tới 7 giờ sáng hôm sau rồi tự gửi, không bị bỏ. Trả lời khách vừa nhắn thì không bị chặn. Vì Nghị định 91/2020 về chống tin nhắn rác.
- Việc chạy ngầm (lịch, vòng lặp, việc trong bảng Công việc) và một nội dung gửi cho nhiều người được tính là quảng cáo. Tin báo đơn, báo giao hàng thì AI đánh dấu "không phải quảng cáo" để gửi ngay.

## [1.160.1] - 2026-12-19
### Sửa lỗi
- **Trang chia sẻ không còn bị treo khi ghi chú có dòng bắt đầu bằng dấu |.** Dòng đó giờ hiện như chữ thường, trang mở ra bình thường.

## [1.160.0] - 2026-12-19
### Thêm mới
- **Quay lại bản trước của một gói trong Chợ ứng dụng.** Cập nhật gói xong, Naota cất bản cũ trên máy. Bản mới chạy không ổn thì bấm **Quay lại bản ...** ngay trên thẻ gói. Bấm lần nữa là lên lại bản mới.
- Cài đặt, dữ liệu và công tắc bật tắt của gói giữ nguyên khi quay lại. Bản cũ bị sửa trên máy hoặc không hợp với bản Naota đang chạy thì Naota nói rõ và không chạy nó.
- **Bản mới không chạy được thì Naota tự giữ bản đang dùng**, không để gói đứng im.

## [1.159.0] - 2026-12-19
### Sửa lỗi
- **Gửi tin từ khung Bàn với Agent không còn làm bot nghỉ.** Trước đây bấm "Gửi khách" trên thẻ tin Agent soạn thì bot dừng trả lời khách đó như khi bạn tự nhắn. Giờ bot vẫn trực, và tin này được tính là việc Naota làm ở tab Thống kê.
- Muốn tự trả lời tiếp thì bấm **Để tôi trả lời** ngay trên thông báo vừa hiện. Cuộc chat bạn đã chọn tự trả lời thì vẫn giữ như cũ.

## [1.158.0] - 2026-12-18
### Cải thiện
- **Mã được trình bày lại cho gọn và dễ đọc hơn.** Bạn dùng không thấy gì khác: mọi tính năng chạy y như cũ.

## [1.157.0] - 2026-12-18
### Thêm mới
- **Báo cáo sáng gửi được về Zalo của bạn.** Ở tab Thống kê trang Chatbot, khi đã bật Báo cáo sáng, tick thêm ô "Gửi cả về Zalo" là mỗi sáng báo cáo tới Zalo qua bot Zalo của bạn (trang Kênh), cùng lúc với chuông và Telegram.
- Ô này tắt sẵn. Bot Zalo chưa bật, hoặc danh sách người được phép có nhiều hơn một người, thì Naota nói rõ lý do và không gửi cho ai khác.

## [1.156.0] - 2026-12-18
### Sửa lỗi
- **Bot không còn tốn thêm một lượt vô ích khi chạm hạn mức token mỗi phút.** Trước đây lỗi "quá hạn mức" của Groq hay lỗi "quá dài" bị hiểu nhầm là ảnh khách gửi quá nặng, Naota thu nhỏ ảnh rồi gửi lại ngay và lại dính đúng lỗi đó.
- Ảnh thật sự quá nặng thì vẫn được thu nhỏ và gửi lại như bản 1.151.0.

## [1.155.0] - 2026-12-18
### Thêm mới
- **Naota tự dọn nhật ký phiên Codex cũ.** Mỗi ngày một lần, nhật ký không dùng quá 7 ngày bị xoá, mỗi tài khoản ChatGPT giữ dưới 3 GB. Máy chủ không còn đầy ổ vì thư mục Codex phình lên hàng chục GB.
- **Chat cũ vẫn dùng tiếp được**, Naota tự nạp lại từ lịch sử của mình. Thống kê token được cập nhật trước mỗi lần dọn nên không mất số liệu.
- Muốn tắt thì đặt `NAOTA_CODEX_LOG_CLEANUP=0`.

## [1.154.0] - 2026-12-18
### Cải thiện
- **Trang Công việc mở nhanh dù đã có rất nhiều việc cũ.** Thử với 200.000 việc: mở bảng từ gần 2 giây còn dưới 0,1 giây. Tốc độ không còn phụ thuộc số việc đã lưu.
- **Thống kê việc và số việc trên thẻ từng trợ lý tải nhanh hơn nhiều lần** khi có nhiều nhóm và nhiều lịch sử.
- **Tìm trong chat nhóm nhanh hơn khoảng 10 lần** ở nhóm có nhiều tin. Hàng đợi và chi tiết việc của nhóm cũng mở nhanh hơn.
- File `Naota/kanban.json` luôn giữ các việc đang làm, kể cả khi bảng có hơn 5.000 việc.

## [1.153.0] - 2026-12-18
### Bảo mật
- **Bot trả lời khách chạy trên Antigravity CLI giờ chỉ có đúng quyền của bot.** Trước đây CLI này nạp cả cấu hình dùng chung của máy, khách lạ có thể chạm tới công cụ của chủ. Nay bot vẫn giữ model bạn chọn, nhưng chỉ thấy công cụ của chính nó; công cụ đọc file và chạy lệnh riêng của CLI bị chặn. Model cố với tới thì lượt bị cắt trước khi khách nhận được gì, rồi hỏi lại một lần.
- Bot cần bản `agy` có lệnh `acp`; thiếu thì thẻ bot nói rõ cần cập nhật. Bot Toàn quyền chạy như cũ.

### Sửa lỗi
- **Bot Zalo nhận ra mình bị tag ngay cả sau khi khởi động lại**, không còn im khi khách tag bot trong nhóm.
- Lượt Antigravity không có câu trả lời giờ báo đúng nguyên nhân, không bảo nâng cấp CLI nữa.

## [1.152.0] - 2026-12-17
### Thêm mới
- **Báo cáo sáng kèm số bán từ POS.** Ở ô Báo cáo sáng (tab Thống kê trang Chatbot) có thêm ô **Kèm số bán POS**, tắt sẵn. Tick vào thì mỗi sáng báo cáo có số đơn và doanh thu hôm qua so với hôm kia, đọc từ POS đã nối vào bộ não chính.
- Naota chỉ đọc POS, không sửa gì. Đơn huỷ hay hoàn không tính. Không đọc được POS thì báo cáo nói rõ lý do, không đoán số.

## [1.151.0] - 2026-12-17
### Sửa lỗi
- **Ảnh nặng quá cũng được xem.** Ảnh dán vào chat hay ảnh khách gửi bot mà vượt cỡ nhà cung cấp cho phép thì Naota tự thu nhỏ rồi gửi lại cho đúng model đó, không còn báo nhầm "model không nhìn được ảnh" hay tốn thêm một bộ não khác xem hộ.

## [1.150.0] - 2026-12-17
### Sửa lỗi
- **Dùng API key cũng xem được ảnh dán vào chat.** Với OpenRouter, Gemini API, Anthropic API..., ảnh kéo thả hay dán vào khung chat giờ tới thẳng model đang chạy. Model không nhận ảnh thì Naota nói rõ, không đoán.
- **Thẻ Claude Code trên Windows báo khi chưa có token dài hạn**, bằng dòng vàng cạnh nút Dán token.

## [1.149.0] - 2026-12-17
### Thêm mới
- **Tìm Fanpage trong hộp Fanpage đã kết nối.** Có từ 5 trang trở lên thì có ô tìm: gõ tên trang (không dấu cũng được), Page ID, Instagram hay tên bot là lọc ra ngay.
### Cải thiện
- **Nút trên mỗi Fanpage gọn thành biểu tượng** trên một hàng. Các hộp kết nối không còn tràn ra ngoài màn hình điện thoại.

## [1.148.0] - 2026-12-17
### Sửa lỗi
- **Hết hộp lỗi "Can not find script file" bật lên mỗi phút trên Windows.** Gỡ Naota giờ xoá luôn tác vụ canh máy chủ; tác vụ cũ được tự đăng ký lại khi khởi động.
### Cải thiện
- **Tải cả thư mục có báo "Đang nén" kèm thanh phần trăm thật.** Không còn trông như bấm hụt khi thư mục lớn; dòng báo tự tắt khi file bắt đầu tải về.

## [1.147.0] - 2026-12-16
### Thêm mới
- **Báo cáo sáng một chạm.** Trang Chatbot, tab Thống kê có ô **Báo cáo sáng**. Tick một lần là mỗi sáng (7:00, đổi giờ được) Naota gửi về chuông và Telegram số khách nhắn, khách mới, tin khách, số tin A.I. và bạn trả lời của hôm qua, so với hôm kia.
- Báo cáo kèm số khách **đang chờ bạn trả lời** và **đơn nháp chờ duyệt**, để mở máy là biết việc đầu ngày. Không tốn lượt model nào. Mặc định tắt; bấm **Gửi thử** để xem ngay một bản.

## [1.146.0] - 2026-12-16
### Bảo mật
- **Mật khẩu nằm trong đường link được che.** Link dạng `https://tên:mật-khẩu@máy` (proxy, kho git, máy chủ nội bộ) hiện trong kết quả lệnh, lỗi hay nhật ký giờ chỉ còn `tên:***@máy`.

## [1.145.0] - 2026-12-16
### Bảo mật
- **Mã phiên đăng nhập không còn nằm nguyên văn trên đĩa.** Naota chỉ lưu bản băm, ai đọc được file phiên cũng không đăng nhập thành bạn được. Cập nhật không làm bạn bị đăng xuất.
### Sửa lỗi
- **Bảy thông báo ngắn trước đây không bao giờ hiện, giờ đã hiện**, ví dụ khi bật tắt "tự xếp chat vào dự án" hay khi đổi tên file trùng tên.
### Cải thiện
- **Thông báo dài đọc được trên điện thoại:** rộng theo chữ và ở lại lâu hơn khi câu dài.

## [1.144.0] - 2026-12-16
### Thêm mới
- **Giờ trực của bot có ô Múi giờ.** Mặc định theo múi giờ trong Cài đặt. Bot bán cho khách ở nơi khác thì chọn múi giờ của khách, để 08:00 là 08:00 giờ bên đó.
### Sửa lỗi
- **Bot và nút A.I. trả lời không còn báo lỗi ngay khi ChatGPT quá tải.** Naota tự thử lại vài lần; bot bật "Model hết lượt hoặc quá tải" thì chuyển sang model kế tiếp. Lượt trả lời đầu sau khi khởi động không còn làm khựng các bot khác.
### Cải thiện
- **A.I. trả lời soạn nhanh hơn.** Tra tài liệu, xem ảnh khách gửi và đoán cách xưng hô chạy cùng lúc, khách mới không còn chờ thêm tới 12 giây.

## [1.143.0] - 2026-12-16
### Thêm mới
- **Chọn cỡ chữ cho cả app: Nhỏ, Vừa, Lớn, Rất lớn.** Ở đầu tab Chung trong Cài đặt. Bấm là đổi ngay, mỗi máy nhớ riêng. Trên máy tính, mục này chỉ cách phóng to bằng Ctrl và dấu +.
### Sửa lỗi
- **Hòm thư Chatbot lúc trống không còn lệch:** biểu tượng (i) và biểu tượng trong nút không còn bị vẽ to và mờ.
- **Dải báo "Chưa kết nối Model AI" hiện đúng câu ngay** khi vừa mở app, không còn hiện mã kỹ thuật.
### Cải thiện
- **Chuyển trang nhanh hơn hẳn, nhất là trên điện thoại:** bỏ hiệu ứng mờ dần, trang mới hiện ngay. Nền sao nghỉ hẳn khi bạn đang ở trang khác.

## [1.142.0] - 2026-12-15
### Thêm mới
- **Khách chốt đơn là có đơn nháp chờ bạn duyệt.** Bật ở trang Chatbot, phần cài đặt của bot: "Khách chốt đơn: tự tạo đơn nháp". Khách gửi số điện thoại hoặc nói chốt, giao về... rồi ngưng nhắn vài phút thì A.I. tự điền đơn nháp trong bảng Thông tin của cuộc chat và báo bạn ở chuông.
- Bạn vẫn soát, sửa và bấm Duyệt như trước. Không gửi gì cho khách, không ghi vào POS, không thay đơn bạn đã tự tạo hay đã duyệt. Mặc định tắt vì mỗi đơn nháp tốn một lượt model nền.

## [1.141.0] - 2026-12-15
### Sửa lỗi
- **Skill dài không còn bị cắt mất đoạn giữa.** Với bộ não chạy bằng khoá API (OpenRouter, Anthropic API, Gemini, DeepSeek...), skill dài hơn khoảng 8.000 ký tự trước đây chỉ tới model phần đầu và phần cuối, nên các mẫu file nằm giữa (ví dụ mẫu Loop, mẫu Plugin của naota-builder) bị mất. Giờ model nhận cả skill như khi chạy bằng Claude Code.

## [1.140.0] - 2026-12-15
### Thêm mới
- **Cập nhật Claude Code và Codex ngay trên thẻ.** Mở trang Models là Naota xem có bản mới chưa; có thì thẻ hiện nút Cập nhật. Bật Tự cập nhật thì Naota tự lên bản mới.
### Sửa lỗi
- **Tạo tệp hay đổi tên trùng tên không còn làm mất tệp cũ.** Naota báo tên đã có ngay trong ô đặt tên và giữ nguyên tệp cũ, cả ở trang Tệp lẫn cây ghi chú.
### Cải thiện
- **Codex vẫn cập nhật được khi máy không cho ghi thư mục npm chung** (VPS, Docker): Naota cài bản mới vào thư mục của người dùng.

## [1.139.0] - 2026-12-15
### Sửa lỗi
- **Naota Gate chỉ hiện tool chung cho AI bên ngoài.** ChatGPT hay Claude nối qua Gate không còn thấy tool riêng của một tài khoản (ví dụ tool gửi tin của một nick Zalo). Tool đó vẫn tìm và chạy được qua ô tìm tool.
### Cải thiện
- **Bước kiểm chứng soát cả con số.** Nghiệm thu việc nền, bước kiểm của workflow và Loop dùng chung 6 tiêu chí, có soát số khớp nguồn và số khớp nhau. Chỉ đánh trượt khi chỉ ra được chỗ sai, nên việc làm đúng không bị chạy lại oan.
### Bảo mật
- **Tin khách không thành luật chủ.** Ở khung Bàn với Agent, luật Agent tự ghi giờ hiện thành thẻ chờ bạn bấm lưu. Tự học chỉ đọc câu bạn gõ, không đọc nhầm tin khách là lời bạn.
- **Trợ lý chạy nền chỉ nhớ "luật" có bằng chứng.** Câu kiểu "từ giờ luôn làm X" đọc được từ tin khách, trang web hay agent khác bị bỏ nếu không nói rõ tình huống và bằng chứng. Luật bạn dặn thẳng trong chat vẫn nhớ như cũ.

## [1.138.0] - 2026-12-15
### Sửa lỗi
- **Zalo bị đăng xuất giờ đăng nhập lại ngay trên thẻ.** Thẻ báo rõ Zalo đã đăng xuất, nút Kết nối lại mở mã QR. Quét bằng đúng nick đó là xong: bộ não, bot và lịch sử tin nhắn giữ nguyên.
- **Đăng nhập Webcake Landing chạy được trên VPS.** Đăng nhập xong, tab hiện một trang không tải được: chép địa chỉ trang đó dán vào ô Naota mở sẵn là kết nối xong.
- **Thông báo lỗi đăng nhập không còn nhắc nhầm Meta Ads.** Máy chủ từ chối thì Naota nói đúng lý do, kèm tên thẻ khác của cùng dịch vụ (ví dụ thẻ Webcake Landing chạy trên máy với JWT).

## [1.137.0] - 2026-12-13
### Thêm mới
- **Đơn nháp đẩy thẳng sang POS.** Đơn nháp đã duyệt có nút **Đẩy sang POS** khi bạn đã nối một POS cho tạo đơn. Bạn xem trước POS sẽ nhận gì, bấm **Gửi ngay** mới ghi vào POS.
- **Mã đơn POS vào hồ sơ khách.** POS trả mã đơn thì bảng Thông tin hiện mã đó, hồ sơ khách thêm dòng "Đơn đã tạo trên POS". Mỗi đơn nháp chỉ gửi được một lần.
- **Không gửi nửa vời.** POS đòi thứ đơn nháp không có (mã sản phẩm, mã tỉnh) thì Naota nói rõ thiếu gì và không gửi. POS không xác nhận rõ thì Naota nhắc kiểm trong POS trước khi gửi lại.

## [1.136.0] - 2026-12-13
### Bảo mật
- **Chặn chặt hơn link trỏ vào máy chủ.** Máy chạy Naota ở mạng chỉ có IPv6 (NAT64) từng để lọt một số link trá hình trỏ vào chính máy hoặc vào dịch vụ giữ khoá của máy chủ đám mây. Giờ các link đó bị chặn khi bot tải ảnh, tải file Zalo, theo dõi trang web, cài gói, gọi webhook và kết nối MCP. Trang web thật vẫn mở bình thường.

## [1.135.0] - 2026-12-13
### Bảo mật
- **Khoá trong đường link được che.** Khi Facebook, Threads hay một kết nối báo lỗi, đường link trong câu lỗi từng mang nguyên mã truy cập Trang. Giờ mã đó bị che trước khi vào nhật ký, kết quả công cụ hay lượt của A.I.
- **Mật khẩu viết thường cũng được che.** Dòng như `password=...`, `client_secret=...`, mật khẩu trong ngoặc kép có dấu nháy, khoá đối tác của sàn đều bị che. Chữ thường và đoạn code vẫn giữ nguyên để A.I. đọc được.

## [1.134.0] - 2026-12-13
### Sửa lỗi
- **Bot chăm khách giữ đúng vai ngay tin đầu.** Bot Toàn quyền không còn chào khách bằng giọng Naota khi khách chỉ gửi "Xin chào" hay sticker.
- **Trang Messenger hết bị điếc khi Meta gặp lỗi.** Bot tự thử lại nhiều lần đến khi nghe được tin. Tin khách gửi trong lúc chờ vẫn được đưa vào Hộp thư.
- **Phiên Claude đầy tự khôi phục.** Câu "Autocompact is thrashing" không còn gửi tới khách, Naota mở phiên mới từ lịch sử đã lưu.
- **Sửa thêm vài lỗi nhỏ.** Lỗi ETARGET ở Zalo và trình kết nối npm tự hết. Cảnh báo link file chỉ hiện khi file thật sự thiếu, và dùng đúng ngôn ngữ của giao diện. Antigravity nhận ra lượt nào do chủ gửi.

## [1.133.0] - 2026-12-13
### Cải thiện
- Model Astra 6.3 dùng đúng mức suy nghĩ bạn chọn khi chạy bằng OpenAI API. Bảng chi phí ước tính có thêm giá của Astra 6.3 và 6.2.
- **Trợ lý chỉ ghi nhớ bài học có bằng chứng.** Mỗi bài học nói rõ ba thứ: gặp tình huống nào, làm gì, và lần chạy vừa rồi thấy gì chứng minh. Bài học đoán mò, không có bằng chứng thì bị bỏ.
- **Bài học đúng nhiều lần không bị nhân bản.** Cùng tình huống và cách làm thì tính là một bài. Bài gặp lại được đưa lên đầu kèm bằng chứng mới, nên không bị bài mới đẩy ra.
### Bảo mật
- **Mật khẩu admin và token của Naota không còn lọt sang công cụ bên ngoài.** Claude Code, Codex, Grok, Antigravity và các MCP chạy trên máy không còn thấy các biến bí mật của Naota, nên không vô tình in chúng ra. MCP bên thứ ba cũng không nhận khoá API của máy chủ, trừ khoá bạn đặt riêng cho kết nối đó.

## [1.132.0] - 2026-12-12
### Thêm mới
- **Đơn nháp từ chat.** Khách chốt món trong tin nhắn thì bạn mở bảng Thông tin của cuộc chat, bấm **Tạo đơn nháp từ chat**: A.I. điền sẵn người nhận, số điện thoại, địa chỉ, món và số lượng.
- **Mỗi ô có câu gốc của khách ngay bên dưới**, soát một lần là xong. Ô nào A.I. không chỉ ra được câu gốc thì bỏ trống, không đoán.
- Bạn sửa được mọi ô, rồi bấm **Duyệt** hoặc **Chép đơn** để dán sang POS, sổ đơn. Đơn nháp không gửi gì cho khách, không ghi vào POS; mỗi lần tạo tốn một lượt model chạy nền.

## [1.131.0] - 2026-12-12
### Sửa lỗi
- **Bot trả lời khách trong nhóm không còn gộp tin của hai người làm một.** Lúc bot đang bận mà hai khách cùng nhắn, trước đây bot đọc chung cả hai rồi trả lời như thể một người nói. Nay tin của mỗi người thành một lượt riêng, bot trả lời đúng người, lần lượt.

## [1.130.0] - 2026-12-11
### Cải thiện
- **Hồ sơ khách ghi cả đơn mua ở chỗ khác.** Khi bot tra đơn trên POS (khách mua tại quầy hay kênh khác), đơn nào mang đúng số điện thoại của khách thì thành dòng "Đơn trên POS" kèm ngày đặt, mã đơn, món và tổng tiền.
- **Không lẫn đơn của người khác.** Đơn không có số điện thoại, hay số không khớp với số khách đã để lại, thì không ghi. Hồ sơ vẫn giữ 5 đơn gần nhất, bạn xoá được ở ô ghi chú.

## [1.129.0] - 2026-12-11
### Sửa lỗi
- **Khách gửi ảnh hay file mà máy không tải về được, bot nói thật là chưa xem được và nhờ gửi lại**, không đoán nội dung ảnh. Đúng cho Telegram, Messenger, WhatsApp và WeChat.
### Bảo mật
- **Lỗi tải ảnh từ Telegram không còn lộ khoá bot.** Trước đây dòng báo lỗi có thể chứa đường dẫn mang khoá bot, nằm trong hộp thư và lượt chat của model. Nay chi tiết lỗi chỉ ghi vào nhật ký máy, đã che khoá.

## [1.128.0] - 2026-12-11
### Sửa lỗi
- **Bot trả lời khách gọn hơn.** Không còn gửi kèm câu "Để em kiểm tra..." trước khi tra cứu, và không tự trả lời khi khách chỉ thả cảm xúc vào tin có tên bot. Bot kênh Pancake bật được cho từng cuộc chat.
- **Kết nối Zalo bằng mã QR không còn kẹt ở "Đang khởi động".** Mã hiện ngay, mở lại hộp thoại không sinh thêm lượt đăng nhập.
- **Telegram chạy Antigravity hay Grok nhận được tin thoại và ảnh**, cùng vài sửa lỗi cho Docker, Claude in Chrome và máy chỉ có Edge.
### Cải thiện
- **Bấm kết quả tìm trong lịch sử chat là mở đúng tin có chữ đó**, video trong bộ não phát ngay trong chat, bot đọc được Google Sheet, Doc dài tới 500.000 ký tự.

## [1.127.0] - 2026-12-11
### Sửa lỗi
- **Gõ trong "Bàn với Agent" trên điện thoại không còn mất con trỏ.** Lúc bàn phím bật, khung chỉ giữ tên agent, tin nhắn và ô nhập. Viết dài thì ô tự cuộn bên trong.
- **Không còn đơ khi viết dài**, bấm nút trúng chỗ, danh sách tin bám theo tin mới nhất. Ô trả lời khách cũng gọn lại lúc bàn phím bật.
- **Cài gói trên Windows không còn báo lỗi thiếu file** với gói có thư mục lồng sâu, cả gói lẫn plugin zip.

## [1.126.0] - 2026-12-11
### Thêm mới
- **Tài khoản gói bị khoá thì Naota ngắt cả thẻ.** Trước đây Naota chạy tiếp ngay bằng tài khoản kế, dễ bị khoá lây. Nay chat, chatbot và việc nền chuyển sang thẻ kế, chuông báo một lần. Bạn tắt hoặc gỡ tài khoản bị khoá thì thẻ chạy lại.
- **ChatGPT bị ngắt thì đọc giọng nói, xem ảnh, tạo ảnh và cuộc gọi cũng dừng**, không gọi lén tài khoản nào của thẻ.
### Cải thiện
- **Thẻ Antigravity nói rõ rủi ro bị khoá** trong nút (i), và nhắc đừng thêm tài khoản Google chính.
### Bảo mật
- **Token tài khoản gói phụ chỉ chủ máy mở được**, không lọt vào git. Khách nhắn câu báo khoá cho chatbot cũng không ngắt được thẻ của bạn.

## [1.125.0] - 2026-12-10
### Cải thiện
- **Hồ sơ khách ghi đơn thật trên POS.** Khi bot lên đơn cho khách và POS xác nhận, hồ sơ khách có thêm dòng "Đơn đã tạo trên POS" với mã đơn, món, tổng tiền và ngày. Lần sau khách nhắn, bot biết khách đã mua gì thật, không chỉ dựa vào lời trong chat.
- Đơn bị POS từ chối hay chưa có mã đơn thì không ghi. Hồ sơ giữ 5 đơn gần nhất, bạn xem và xoá được ở ô ghi chú của bảng Thông tin.

## [1.124.0] - 2026-12-10
### Bảo mật
- **Khoá quản trị Muse Gateway không bị gửi nhầm chỗ.** Nếu địa chỉ gateway chuyển hướng sang một máy chủ khác, Naota bỏ khoá ra trước khi đi tiếp, nên khoá chỉ tới đúng máy anh đã điền.

## [1.123.0] - 2026-12-10
### Cải thiện
- **Thẻ "Cần bạn" nói rõ việc cần làm.** Ở tab Công việc của cộng sự, dòng đầu thẻ gọi tên quyết định (trả lời, duyệt, cho phép...) và đã chờ bao lâu. Thân thẻ ghi đủ câu hỏi và phần đã làm, khỏi phải mở việc.
- **Giải quyết ngay trên thẻ.** Có sẵn ô trả lời và các nút Sửa lại, Nhận như vậy, Duyệt, Cho phép, Thử lại. Trên điện thoại chữ to hơn, nút chính rộng hết thẻ.
- **Thẻ "Đang chờ" nói chờ cái gì.** AI tự vận hành đang tắt thì thẻ báo rõ việc sẽ không tự chạy, kèm nút bật lên hoặc chạy riêng việc đó.

## [1.122.0] - 2026-12-10
### Thêm mới
- **Nút bấm trên Telegram.** Bản nháp hay câu hỏi Naota gửi qua Telegram giờ có nút bấm ngay dưới tin (ví dụ Đăng, Sửa, Bỏ). Bấm một cái là Naota làm luôn.
- **Webhook chạy thẳng công cụ**, không qua AI, nên báo ngay và không tốn token. Có nút thử với dữ liệu mẫu trước khi lưu.

### Sửa lỗi
- **Messenger không lỡ tin khách.** Naota đối chiếu hộp thư Trang với Hộp thư của mình, báo khi có tin bị lỡ. Khách gửi ảnh rồi nhắn thêm thì bot trả lời một lần. Đồng hồ máy chủ chạy sai giờ cũng không làm bot im lặng.
- **Bot báo "cần người" đúng hơn.** Bot tự biết lúc nào cần bạn vào giúp, dù bạn đổi cách bot nói. Bot chỉ báo khách chuyển tin lỗi khi lỗi thật, Hộp thư hiện bot đã chuyển tin cho ai.

## [1.121.0] - 2026-12-10
### Sửa lỗi
- **Zalo hiểu khách hơn.** Khách gửi ghim vị trí thì bot đọc được để trả lời. Khách mở đầu bằng một sticker thì bot chào lại. Trong nhóm, bot xem đủ cả loạt ảnh và đọc được file PDF gửi từ trước.
- **Đọc chữ không hụt câu.** Mic nghe thiếu thì Naota tự nghe lại hoặc nhờ bộ nghe khác, bạn không phải nói lại.
- **Việc chạy nền lâu vẫn dừng được**, và danh sách không còn báo "vẫn chạy" cho việc đã xong.
- Khách bấm nút menu trên WeChat được bot trả lời. Naota chạy bằng Claude Code dùng được Claude in Chrome trong chat của bạn.

## [1.120.0] - 2026-12-09
### Cải thiện
- **Tạo file Word, Excel, PowerPoint chạy chắc chắn.** NAOTA giờ cài sẵn ba bộ công cụ tạo file văn phòng. Cài gói Hermes · Office trong Chợ ứng dụng rồi bảo NAOTA "làm file Word" hay "làm file Excel" là nhận được file, không còn lúc được lúc báo lỗi thiếu thư viện.

## [1.119.0] - 2026-12-09
### Cải thiện
- **Hồ sơ khách ghi ngày cho từng điều.** Mỗi dòng trong hồ sơ khách (ô ghi chú ở bảng Thông tin của trang Hội thoại) giờ có ngày biết điều đó, ví dụ "Quan tâm: áo khoác (05/12/2026)". Bạn nhìn là biết khách thích gì từ bao giờ.
- **Địa chỉ mới thay địa chỉ cũ.** Khách đổi địa chỉ, số điện thoại hay email thì hồ sơ giữ cái mới làm cái chính, cái cũ chuyển sang dòng "Địa chỉ cũ" kèm ngày. Bot đọc hồ sơ và giao theo cái mới, không gửi nhầm về chỗ cũ.

## [1.118.0] - 2026-12-09
### Bảo mật
- **Che cả những khoá không có dạng quen.** Khoá của phần mềm bán hàng, giao vận hay sàn thường không có đầu nhận dạng như khoá AI, nên trước đây lọt nguyên văn khi trợ lý mở file cấu hình trong terminal hay đọc trang web. Giờ Naota nhận ra khoá theo tên ô chứa nó (mật khẩu, token, API key...) và che đi trước khi trợ lý đọc hay ghi vào nhật ký chat.
- **Khoá toàn chữ số cũng được che.** Trước đây một khoá chỉ có số đi qua mà không bị che.

## [1.117.0] - 2026-12-09
### Thêm mới
- **Mỗi nhóm tự chọn lúc A.I. lên tiếng.** Trên trang Hội thoại, ở bảng Thông tin, ô "Ở nhóm này, A.I. lên tiếng khi" nay chỉ áp cho nhóm đang mở. Vì vậy một nhóm để "Mọi tin", nhóm khác để "Được gọi tên" cũng được. Chọn mục đầu "Theo cài đặt bot" thì nhóm dùng cài đặt chung như cũ. Trước kia, đổi ô này là đổi luôn cho mọi nhóm của bot.

## [1.116.0] - 2026-12-09
### Thêm mới
- **Đổi trợ lý phụ trách cho lịch có sẵn ngay trong chat.** Nói "chuyển các lịch này sang trợ lý X" là Naota đổi được, cả nhắc hẹn lẫn việc lặp, không phải xoá đi tạo lại. Từ lần chạy tới, việc chạy bằng vai trợ lý mới; nói "trả về Naota" để gỡ.
- **Danh sách lịch trong chat ghi rõ ai đang chạy từng việc.** Hai trợ lý trùng tên thì Naota hỏi lại, không đoán.
### Cải thiện
- **Tin thoại của Naota tới Telegram đúng dạng tin nhắn thoại.** Bảo Naota "đọc cho tôi nghe" hay bật **Đọc thành tiếng** cho nhắc hẹn, bot gửi tin nhắn thoại có sóng âm và nút tua 1,5x, 2x như người ghi âm, không còn là file nhạc mp3. Máy chủ thiếu ffmpeg hay bạn đã tắt nhận tin nhắn thoại thì vẫn nhận file mp3 như trước.
- **Hướng dẫn nói đúng cách Naota nghe tin thoại** trên Telegram, Zalo và các kênh khác. Không còn bắt buộc key Groq: gói ChatGPT, key OpenAI hay Gemini, hoặc bộ nghe offline đều dùng được.

## [1.115.0] - 2026-12-09
### Sửa lỗi
- **Messenger báo đúng lỗi khi Meta chặn app**, chỉ cách gỡ thay vì bảo nhầm là app đang ở chế độ phát triển.
- **Giọng nói ổn hơn.** Giọng Edge rớt mạng thì tự thử lại, đọc chữ không tự tắt giữa chừng, cuộc gọi giữ đúng cách xưng hô và ngôn ngữ bạn đã lưu.
- **Antigravity nhiều tài khoản chạy đúng.** Việc nền xoay vòng các tài khoản, tài khoản hết lượt nghỉ tới giờ reset, ô chọn model hiện đúng tài khoản đang trả lời.
- **Cập nhật và nhóm cần duyệt an toàn hơn.** Cập nhật không còn vướng file trạng thái máy tự ghi; nhóm cần duyệt chặn trợ lý tự dựng kho git để chạy lệnh, mà không bắt duyệt lệnh chỉ đọc. Merge GitHub bấm lại được sau lỗi bản nháp.

## [1.114.0] - 2026-12-08
### Sửa lỗi
- **Cuộc chat dài giữ đúng ngôn ngữ của bạn.** Với bộ não dùng API key, khi cuộc chat dài Naota tóm tắt phần đầu để tiết kiệm. Bản tóm tắt đó từng có thể ra tiếng Việt dù bạn chat bằng tiếng Anh, kéo các câu trả lời sau lệch ngôn ngữ. Giờ tóm tắt luôn viết bằng ngôn ngữ bạn gõ, tên riêng và đường dẫn giữ nguyên.

## [1.113.0] - 2026-12-08
### Sửa lỗi
- **Bộ não API không còn chạy công cụ với tham số rỗng.** Với DeepSeek, Groq, Ollama, OpenRouter và các bộ não dùng API key, khi model viết sai một dấu phẩy trong lệnh gọi công cụ, Naota từng chạy công cụ đó mà không có nội dung gì (ví dụ gửi tin trống, ghi file trống). Giờ lỗi nhỏ được tự sửa và công cụ chạy đúng nội dung model muốn.
- **Lệnh gọi bị cắt dở thì không chạy, model được báo để gửi lại.** Lượt chat cũng không còn hỏng giữa chừng vì một lệnh gọi viết sai.

## [1.111.0] - 2026-12-08
### Sửa lỗi
- **Số phiên bản và nút Cập nhật ở góc dưới bên trái lại nằm cùng một hàng.** Ở bản trước, nút Cập nhật bị rơi xuống dòng dưới trông lệch. Giờ cả hai gọn trên một hàng, kể cả khi nút đổi thành "Có bản mới".

## [1.110.0] - 2026-12-08
### Cải thiện
- **Bỏ dòng "by Hoàng Ngọc Vương" ở góc dưới bên trái.** Góc đó giờ ghi gọn "NAOTA v1.110.0" cạnh nút Cập nhật, không còn tên người, hợp với người giới thiệu NAOTA cho người khác.

## [1.109.0] - 2026-12-08
### Sửa lỗi
- **Trả lời bình luận dưới bài ảnh không còn tách thành bình luận mới.** Trước kia trên Messenger, với bài chỉ có một tấm ảnh, câu trả lời của bot hay của bạn hiện ra thành bình luận riêng dưới bài chứ không nằm dưới bình luận của khách. Nay câu trả lời nằm đúng vị trí.
- **Ảnh dán hoặc kéo vào ô trả lời khách nay đi kèm đúng câu trả lời đó.** Trước kia ở Chatbot > Hội thoại, ảnh dán bằng Ctrl+V hay kéo thả vào ô trả lời lại chạy sang khung chat chính đang ẩn. Nay ảnh và file vào thẳng câu trả lời gửi khách, giống khi bấm nút +. Riêng luồng bình luận Facebook vẫn chỉ nhận ảnh.

## [1.108.0] - 2026-12-08
### Sửa lỗi
- **Bộ não đặt tên có dấu không còn mất hết công cụ.** Trên engine Claude Code, bộ não tên tiếng Việt có dấu (như "Công việc") làm Naota mất toàn bộ công cụ: Zalo, bán hàng, file, việc, nhắc lịch. Giờ tên bộ não được mã hoá đúng cho mọi engine, cả việc chạy nền.
- **Nhân viên vừa nhắn khách thì bot không chen vào nữa.** Trước kia ở Messenger và Zalo OA, bot đã bật "Nhường khi bạn nhắn tay" vẫn chen lời nếu khách đáp nhân viên trong vòng 10 giây. Nay bot nhường đủ khoảng thời gian đã đặt.

## [1.107.0] - 2026-12-08
### Thêm mới
- **Agent đang làm vẫn nhận thêm tin trong Bàn với Agent.** Gõ thêm và bấm Gửi thì tin đi thẳng vào phần việc đang chạy, giống khung chat chính. Dòng dưới tin cho biết Agent đã đọc, sẽ làm ngay sau đó, hay đã bỏ do bấm Dừng.
- **Khung Bàn với Agent có chỗ chọn model và mức suy nghĩ.** Dưới ô nhập có hai nút, mở ra đúng danh sách model và thanh mức suy nghĩ như ở khung chat chính. Lựa chọn này chỉ dùng cho cuộc bàn về khách đó. Cài đặt của Agent và của bot trả lời khách không đổi.
- **Có nút Gọi để nói chuyện thẳng với Agent.** Bạn nói xong thì tin tự gửi đi, Agent đáp bằng giọng nói rồi nghe tiếp. Agent đang nghĩ mà bạn nói thêm thì lời đó đi thẳng vào phần việc đang chạy. Có các nút Ngắt lời, Tắt mic và Cúp máy. Bắt đầu gọi ở đây thì cuộc gọi đang có ở khung chat chính sẽ dừng trước.
### Sửa lỗi
- **Bot gửi tin nhắn riêng trước, rồi mới trả lời công khai dưới bình luận.** Câu "kiểm tra tin nhắn" chỉ hiện sau khi tin riêng đã gửi đi. Nếu gửi lỗi, chủ được báo ngay để nhắn tay trong Hộp thư. Nếu Meta báo bình luận này đã có tin riêng thì bot lặng lẽ bỏ qua, kể cả mã -1 kiểu Instagram.
### Cải thiện
- **Hết trễ khi gõ chữ trong khung Bàn với Agent.** Ô nhập giờ tự giãn bằng CSS, không đo lại cả trang Hộp thư sau mỗi lần bấm phím.

## [1.106.0] - 2026-12-07
### Cải thiện
- **Tự học chỉ chạy khi bạn đang chat.** Không còn mẻ học tự mở 15 phút sau khi bạn rời đi. Bạn quay lại sau một lúc nghỉ thì Naota học cuộc trò chuyện trước, chat liền một mạch thì 2 tiếng học một lần, nói "ghi nhớ giúp" thì học ngay. Không ai nhắn thì không tốn lượt model nào.
- **Không học hội thoại của khách với chatbot.** Tự học chỉ đọc tin bạn tự nhắn. Hàng chờ học lưu xuống đĩa nên bấm Cập nhật không mất phần chưa học.
### Sửa lỗi
- **AI khác đổi effort qua Naota Gate là giữ nguyên cho cả hội thoại**, giống như đổi model: chip Effort hiện đúng mức mới, bạn đổi lại trên chip được.

## [1.105.0] - 2026-12-07
### Thêm mới
- **Thẻ Google Maps trong kho Kết nối.** Naota tìm quán, cửa hàng, đối thủ quanh một khu vực kèm link Maps, tính đường đi, xem thời tiết. Chỉ cần dán một API key Google Cloud, mức Chỉ đọc là đủ.
### Sửa lỗi
- **Key sai không còn báo xanh giả.** Bấm Kết nối, Test kết nối hay Lưu và kiểm tra thì Naota gọi thử thật, đèn giữ màu đỏ tới khi key được sửa. Lỗi key của Google nói rõ sai ở đâu.
- **Ô tìm kiếm không còn bị trình duyệt tưởng là ô đăng nhập.** Chrome thôi gợi ý mật khẩu đã lưu ở ô tìm kiếm và thôi điền mật khẩu vào ô dán API key, token.

## [1.104.0] - 2026-12-07
### Thêm mới
- **Chọn khung khi tải ảnh đại diện.** Chọn ảnh xong, bạn kéo dời và phóng to, thu nhỏ ảnh trong một khung tròn. Áp dụng cho trợ lý, Team và linh vật.
- **Bấm vào ảnh đại diện để xem ảnh gốc.** Ở phần cài đặt trợ lý và Team, bấm ảnh tự tải lên là mở cả tấm, phóng to và tải về được. Ảnh tải lên từ trước chỉ còn bản nhỏ: tải lại một lần để xem ảnh gốc.
### Cải thiện
- **Xoá hội thoại là xoá luôn file đã gửi trong đó** (ảnh, PDF, file dán vào khung chat), không để nằm lại trên máy chủ.
- File đã lưu vào bộ não, file gắn vào project hay nhóm, file mà chat khác hay việc nền chưa xong còn dùng thì vẫn giữ. Lưu trữ hội thoại vẫn giữ nguyên mọi thứ.

## [1.103.0] - 2026-12-06
### Sửa lỗi
- **Thẻ việc trong khung chat giữ đúng dấu tick.** Trước kia tick xong, chuyển trang rồi quay lại thì thẻ lại như chưa làm, dù việc đã lưu là xong. Nay thẻ lấy trạng thái thật từ Nhiệm vụ, cả với việc tick ở trang Nhiệm vụ.
- **Tên việc trên thẻ hết bị tô xanh như link thường**, giống với dòng việc ở trang Nhiệm vụ.

## [1.102.0] - 2026-12-06
### Cải thiện
- **Trang Trình duyệt rộng ra.** Dòng tiêu đề trang ở trên cùng đã bỏ, chỗ đó nhường cho trang web. Trên điện thoại ô địa chỉ cũng rộng hơn, vì nút chìa khoá chỉ hiện lúc đang mở một trang web.
- **Tab trống có ô gõ địa chỉ ngay chính giữa.** Khi vừa bật hoặc bấm Tab mới, bạn gõ địa chỉ hay từ cần tìm vào ô lớn ở giữa rồi bấm mũi tên. Tab trống nay mang tên Tab mới chứ không còn là about:blank.

## [1.101.0] - 2026-12-05
### Cải thiện
- **Form bot chọn Agent bằng ô tìm.** Gõ tên hay vai trò (không dấu cũng được), mỗi Agent một dòng có ảnh đại diện. Agent đã chọn hiện thành thẻ có nút Sửa và Đổi. Ô tên bot giữ nguyên.
- **Bot mới không chọn sẵn Agent.** Chưa chọn thì form chỉ rõ chỗ cần chọn thay vì báo lỗi chung.
- **Khối "Trả lời ở" gọn hơn.** Mỗi tài khoản là một thẻ có logo, tên và kênh, nút Đổi nằm ở đầu mục.

## [1.100.0] - 2026-12-05
### Thêm mới
- **Trang Trình duyệt (nhóm Năng lực).** Một Chromium thật chạy trên máy cài Naota, hình hiện ngay trong dashboard, dùng được cả trên điện thoại. Tự tắt sau 10 phút không ai xem.
- **Đăng nhập rồi bấm Lưu đăng nhập là xong.** Phiên vào thẳng trang Cookies, không cần xuất cookie bằng tay. Naota chạy trên VPS thì trang web thấy đúng IP của Naota, nên ít bị bắt xác minh lại.
- **Đăng nhập lại trong Trình duyệt.** Mỗi thẻ ở trang Cookies có nút này cho lúc phiên hết hạn.
- **File tải về nằm trong bộ não**, có bảng Tệp đã tải để xoá hay tự dọn sau 30 ngày. Trên Windows trình duyệt tắt cùng Naota.

## [1.99.0] - 2026-12-05
### Thêm mới
- **Nhắc việc và thói quen có thẻ việc ngay trong khung chat.** Thẻ trông như dòng ở trang Nhiệm vụ: có ô tròn để tick xong, tên việc, và nút mở sang Nhiệm vụ.
- **Tick là xong luôn, không cần chuyển trang.** Thói quen tick xong hiện ngọn lửa, việc thường hiện dấu tick xanh, bấm lại để bỏ. Lịch hẹn có biểu tượng lịch, không có ô tick.
- Telegram và Zalo vẫn nhận câu nhắc gọn như cũ.

## [1.98.0] - 2026-12-05
### Thêm mới
- **Bot chờ vài giây ngẫu nhiên rồi mới trả lời.** Mặc định là 3-10 giây, kèm dòng "đang soạn tin", nên giống người thật hơn và nền tảng ít nghi là bot. Mỗi bot tự chỉnh khoảng chờ ở mục "Thời gian phản hồi ngẫu nhiên". Đặt 0 đến 0 thì bot trả lời ngay.
- **Bot đang chờ mà bạn nhận cuộc chat thì bot thôi gửi.** Khi bạn chuyển cuộc chat sang "Tôi trả lời", hay nhân viên trả lời trong lúc bot đang chờ, câu bot định gửi sẽ bị bỏ.
- **Đổi cộng sự chăm riêng một cuộc chat.** Khung "Bàn với Agent" ở trang Hội thoại có nút Đổi: chọn cộng sự khác chăm riêng khách này, khách khác vẫn như cũ. Bấm "Về cộng sự của bot" để trả lại.
### Sửa lỗi
- **Chat với cộng sự không còn hiện dòng "Đã tạo lịch · Hoàn tác".** Dòng này đôi khi hiện cả lịch do việc khác tạo ra. Lịch vẫn tạo bình thường, chat với Naota giữ dòng này như cũ.

## [1.97.0] - 2026-12-05
### Thêm mới
- **Thẻ API tuỳ chỉnh tự học mọi lệnh của API.** Dán địa chỉ và API key là Naota tự tìm file mô tả (OpenAPI, Swagger, Postman), lưu thành bản đồ API để AI tra đúng lệnh rồi gọi. Menu của kết nối cho thấy số lệnh, key gửi tới đâu, và nút làm mới.
- **Code mode ghi dữ liệu được qua API tuỳ chỉnh.** Khi kết nối để ở mức Toàn quyền, một đoạn code có thể tạo, sửa, xoá qua API đó. Số lần ghi có trần cho mỗi lượt và cho mỗi 10 phút.
### Sửa lỗi
- **Làm mới bản đồ API thì gỡ đúng dấu "bị cắt bớt".** Khi file mô tả được đọc lại đủ, thẻ hết báo bản đồ bị cắt từ lần đọc trước.
- **Xoá kết nối API tuỳ chỉnh không để lại bản đồ sót.** Kể cả khi xoá lúc Naota còn đang đọc file mô tả của nó.
- **Lệnh ghi bị chặn không bị tính vào trần 10 phút.** Một loop ở mức giới hạn thử ghi mà bị chặn thì không còn khiến script của bạn bị từ chối ghi trên cùng kết nối.
### Cải thiện
- **Bạn tự đặt cách gửi key thì thẻ ghi rõ.** Menu kết nối hiện "Cách gửi key: bạn tự đặt" chứ không để trống. Mục (i) cũng nói rõ API GraphQL cần Toàn quyền, kể cả khi chỉ đọc.

## [1.96.0] - 2026-12-04
### Cải thiện
- **Hỏi Wiki tốn ít token hơn hẳn.** Naota tìm trong `wiki/` và `sources/` bằng công cụ mới `naota_wiki` rồi chỉ đọc đúng đoạn hay đúng mục cần, thay vì đọc cả mục lục rồi nguyên từng trang. Gõ không dấu vẫn tìm ra.
- **Rõ phần nào bị cắt.** Khi kết quả dài hơn trần, máy luôn giữ đoạn khớp nhất, nêu tên phần đã bỏ và chỉ cách lấy đủ.
- **Bản đồ wiki gọn.** Hỏi "bản đồ wiki" là thấy số trang, trang được nối nhiều nhất, trang mồ côi và link gãy trong khoảng 1.500 ký tự. Tắt bằng `NAOTA_WIKI_RECALL=0`.

## [1.95.0] - 2026-12-04
### Thêm mới
- **Thêm MCP chỉ cần dán link rồi bấm Kết nối.** Naota tự dò máy chủ trước khi lưu: vào được thì xong, đòi đăng nhập thì mở trang đăng nhập ngay, đòi key thì hiện đúng một ô API key. Tên tự điền, phần còn lại nằm trong Nâng cao.
- **Nhờ Naota thêm MCP qua chat thì nhận luôn link đăng nhập.** Đăng nhập xong kết nối tự bật và Naota báo lại vào đúng chat đó.
- **Thẻ kết nối báo đỏ do chưa đăng nhập nay có sẵn nút Đăng nhập trên thẻ.**
### Sửa lỗi
- **Máy chỉ nối OpenRouter (hoặc model khác), có cài Claude Code nhưng chưa đăng nhập, nay chạy bình thường.** Hết báo "Chưa kết nối model AI", hết câu "Claude Code mất đăng nhập" cứ 10 phút một lần. Kênh chat cũng không bao giờ gửi dòng "Not logged in · Please run /login" tới người nhắn.
- **Model chính tự lùi khi cần.** Nếu Claude Code chưa đăng nhập, thẻ đầu tiên chạy được sẽ làm model chính, khớp với trang Models. Khi đăng nhập Claude Code xong, nó tự trở về chỗ cũ.
### Bảo mật
- **Mức chỉ đọc thì chỉ xin quyền đọc.** Khi máy chủ có sẵn quyền đọc riêng, kết nối OAuth ở mức chỉ đọc không xin thêm các quyền kiểu giao dịch, gửi, xoá nữa.

## [1.94.0] - 2026-12-04
### Thêm mới
- **Model của bot hết lượt thì bot chuyển sang model kế tiếp để trả lời.** Cài đặt của mỗi bot có công tắc mới "Hết lượt dùng model: trả lời bằng model kế tiếp". Khi bật, nếu model của bot hết hạn mức (ví dụ Antigravity báo hết quota), bot dùng model kế tiếp theo thứ tự trên trang Models để trả lời khách, vẫn giữ vai Agent và mức quyền của bot. Lượt nào bot đã gọi công cụ thì không chạy lại, tránh làm một việc hai lần. Khách không thấy dòng báo đổi model. Mặc định công tắc tắt.
- **Bot trả lời bình luận Facebook có gắn tên người bình luận.** Câu trả lời công khai của bot dưới một bình luận trên Fanpage giờ gắn tên người đã bình luận (tên tô xanh, họ nhận thông báo). Meta chỉ cho gắn tên khi ứng dụng có tính năng Page Mentioning: Trang nào bị từ chối, hoặc tên hiện ra thành chữ thô, thì Naota tự gửi lại câu trả lời không gắn tên và thôi gắn tên cho Trang đó. Instagram giữ cách cũ.
- **Xếp chat vào dự án bằng lời.** Nhắn "gợi ý xếp các chat chưa có dự án" để Naota liệt kê chat nào hợp dự án nào, kèm mức Chắc hay Có thể và từ khớp. Nhắn "xếp chat này vào dự án X" là Naota xếp luôn. Naota chỉ xét chat của bộ não đang mở và không tự tạo dự án mới. Chat đã ở dự án khác chỉ được chuyển khi bạn nói rõ.
- **Tự xếp chat vào dự án (tuỳ chọn).** Menu chọn dự án ở cột chat có thêm công tắc "Tự xếp chat vào dự án", mặc định tắt. Bật lên thì chat chưa thuộc dự án nào mà rõ là của một dự án sẽ tự được đưa vào đó, kèm dòng "Đã xếp chat này vào dự án" và nút Hoàn tác. Chat chỉ có khả năng thuộc thì hiện dòng gợi ý với nút "Xếp vào". Mỗi chat chỉ báo một lần.
- Ghi chú dự án kiểu "term" được lấy làm từ khoá để nhận ra chat của dự án đó.
### Sửa lỗi
- **Bot chăm khách chạy Claude Code không còn trả lời như trợ lý lập trình.** Lượt của bot giờ chạy trong một thư mục trống riêng, không nạp CLAUDE.md hay cài đặt của chủ, và tin của khách luôn kèm nhãn "[Tin nhắn của khách]". Trước đây, ở tin đầu chỉ có sticker hay vài chữ ngắn, bot có thể hỏi lại khách muốn mình làm gì trong thư mục cài đặt của máy chủ.
- **Bot chăm khách ở mức Toàn quyền không còn quên tin nhân viên gửi tay khi có lượt bị hỏng.** Nếu lượt trước của bot không gửi được gì, lượt sau được xem lại những tin nhân viên và chủ đã gửi trong chat riêng. Nhờ vậy bot không trả lời trái với điều nhân viên vừa nói với khách.
- **Bước workflow chạy nền có giới hạn công cụ, thuộc agent dùng Ollama, nay chạy đúng bằng Ollama.** Trước kia bước này lặng lẽ chạy bằng Claude Code và bỏ qua model Ollama đã chọn. Nay bước chạy bằng Ollama (trên máy hoặc Ollama Cloud), chỉ thấy đúng những công cụ được cấp cho bước đó, không có lệnh máy. Nếu Ollama chưa cài hay không kết nối được, bước báo lỗi rõ ràng, không đổi sang Claude Code.
- **Bot nhóm Zalo ở chế độ Mọi tin trả lời cả khi khách chỉ gửi ảnh không chữ.** Trước kia ở mọi chế độ, ảnh trơn trong nhóm chỉ được nhớ để dùng cho tin sau của người đó, nên bot im lặng khi khách chỉ gửi ảnh. Nay nếu một người gửi nhiều ảnh liền nhau, bot đợi người đó ngừng gửi 20 giây rồi trả lời một lần. Nếu người đó nhắn chữ trong lúc bot đợi, bot trả lời tin chữ kèm ảnh, không trả lời hai lần. Các chế độ khác không đổi.
### Bảo mật
- **Câu trả lời có đường dẫn thư mục của máy chủ không bao giờ tới tay khách.** Naota giữ lại câu đó, không gửi, và báo chủ ở chuông thông báo. Đường dẫn trên máy của chính khách (ví dụ C:\Users) vẫn gửi bình thường.

## [1.93.1] - 2026-12-03
### Sửa lỗi
- **Cập nhật xong không còn dòng cảnh báo "Sửa đổi cục bộ chưa khôi phục được trên bản mới".** Một file ghi hàng chờ thông báo bị đưa nhầm vào bản phát hành, nên lần cập nhật nào Naota cũng tưởng bạn tự sửa mã. Bản mới vẫn cài đúng, chỉ dòng cảnh báo là sai. Lần cập nhật lên bản này có thể còn hiện cảnh báo đó một lần cuối.

## [1.93.0] - 2026-12-03
### Sửa lỗi
- **Mọi việc chạy bằng Claude đều đi đúng thứ tự tài khoản ở thẻ Claude Code.** Trước kia chỉ khung chat, Telegram và việc nền là làm đúng. Còn tóm tắt, đặt tiêu đề, bot có công cụ, quét Wiki, các bước workflow và cuộc gọi thoại vẫn dùng tài khoản 1, kể cả lúc tài khoản 1 đã tắt.
- **Mỗi tài khoản có vòng đo hạn mức riêng.** Đổi sang tài khoản khác thì vòng không còn hiện % và tên gói của tài khoản trước (ví dụ đã đổi sang Max mà vòng vẫn ghi "Claude · Pro" và 71%).
- **Thẻ Claude Code cho biết phiên claude.ai đang chạy dùng email nào, gói nào,** và có nút **Đổi tài khoản claude.ai**. Trước kia "Lấy token mới" chỉ đổi token dự phòng, còn phiên claude.ai cũ (có thể của tài khoản khác) vẫn chạy mà thẻ không báo.
- **Kết nối Claude, bước 2 không lấy được token dự phòng thì thẻ nói rõ bước 1 đã đăng nhập xong,** kèm nút thử lại và Để sau. Trước đây thẻ vẫn ghi "Chưa đăng nhập" nên người dùng tưởng hỏng cả. Naota cũng chờ Claude Code lâu hơn (45 giây) trên máy chậm.
- **Trên Mac, Naota tự đọc được khoá quản trị của Muse Gateway** (trước đây tìm sai thư mục nên phải gõ tay).
- **Gateway đổi cổng (`muse serve --port 8090`) thì Naota tự nhận cổng mới,** không cần gõ lại địa chỉ.
- **Việc định kỳ ghi đúng bộ não của nó.** Công cụ đọc, ghi file của một việc chạy nền trước đây theo bộ não bạn vừa chat gần nhất, nên việc của bộ não A có thể ghi nhầm sang bộ não B. Nay việc nào ghi đúng bộ não của việc đó.
- **Vòng lặp viết code ở mức Toàn quyền ghi được vào thư mục Naota/.** Trước đây nó bị chặn như mức nhẹ hơn.
- **Đọc được đoạn chữ dài trong kết quả công cụ đã lưu.** `naota_query` không còn từ chối khi đường dẫn trỏ vào một đoạn chữ dài hay một khối dữ liệu.
- **Thông báo đổi model kèm số để hoàn tác,** và model bị bỏ qua không còn bị tính là chạy lỗi.
- **Bot trả lời khách nắm được giờ hiện tại,** nhờ đó phân biệt tin đến trước hay sau đơn hàng. Lời khách trong lịch sử hội thoại vẫn giữ nguyên.
- **Trên điện thoại, soạn tin trả lời trong Hộp thư không còn bị bàn phím che.** Lúc sửa bản nháp, các nút phụ tạm ẩn đi và nút Gửi tự cuộn ra chỗ nhìn thấy.
- **Phiếu "đã nhớ" dưới câu trả lời chỉ ghi những điều nhớ trong cuộc chat này,** không lẫn với điều cuộc chat khác vừa lưu.
- **Rời trang Việc khi đang đếm ngược hoàn tác không còn gây báo lỗi.**
- **Windows: Naota tìm thấy Claude Code cài từ bên trong app Claude Desktop,** và câu báo thiếu Claude Code chỉ cách cài lại cho đúng.
- **Lịch dài hết bị mất bước cuối.** Trước kia nội dung lịch bị cắt lặng lẽ ở 2.000 ký tự, nên việc có nhiều bước có thể sót các bước sau. Nay lịch giữ nguyên tới 20.000 ký tự. Dài hơn thì máy báo ngay lúc tạo hay sửa, để bạn rút gọn hoặc tách lịch.
### Cải thiện
- **Nhắc hẹn gọn thành một dải.** Nhắc hẹn và vòng lặp chạy xong thu lại thành một dải một dòng giống dải việc nền trên thanh trên cùng: icon, tên lịch, giờ chạy. Chạm vào dải mới mở kết quả, kèm nút icon mở trang Việc định kỳ. Thẻ lỗi, bị chặn, đang hỏi hay chưa xác minh vẫn mở nguyên để bạn đọc ngay. Nút mở trang trên các thẻ việc giờ là icon, ít chữ hơn.

## [1.92.0] - 2026-12-03
### Sửa lỗi
- **Việc định kỳ của trợ lý có trong khung Công việc.** Trước kia nhắc hẹn và vòng lặp chạy dưới tên một trợ lý chỉ xem được ở trang Nhiệm vụ. Nay khung Công việc của trợ lý đó có nguồn "Việc định kỳ", cho thấy việc đang chạy, giờ chạy tới, cách lặp, và nút Mở dẫn sang trang Nhiệm vụ.
### Cải thiện
- **Việc đã xong được gấp gọn giống Lưu trữ.** Mở khung Công việc là thấy ngay việc còn chạy. Mục Đã xong thu lại thành một dòng, bấm vào mới mở ra, và lựa chọn này được nhớ.

## [1.91.0] - 2026-12-03
### Sửa lỗi
- **Anthropic API không còn dừng giữa chừng khi gọi công cụ:** với Claude Opus 5.5, Sonnet 5.5 và Fable, lượt nhiều bước từng hỏng với lỗi "Invalid signature in thinking block ... bound to a different conversation" sau khi Naota rút gọn kết quả công cụ cũ. Giờ Naota báo cho Anthropic bỏ qua các khối suy nghĩ cũ không còn khớp, hoặc tự gỡ chúng rồi gửi lại, nên lượt chạy tiếp tới cuối.
- **Haiku 5.5 bật "độ sâu suy nghĩ" được:** trước đây Naota gửi kiểu cài đặt cũ mà model này từ chối.
- **Con trỏ hết nhảy lung tung sau thẻ agent hay skill:** khi chọn một agent hay skill trong ô chat rồi gõ tiếp, con trỏ đứng đúng sau chữ vừa gõ, không lùi lại gần một ký tự, cả trên điện thoại và máy tính.
- **Bot không còn chèn tên app cờ bạc hay web đen tiếng Trung vào câu trả lời.** Model đời GPT-4o trở về sau thỉnh thoảng nhả bừa một cụm chữ Hán rác (ví dụ tên app cờ bạc "彩神争霸电脑版"), nhất là khi câu trả lời rất ngắn. Naota nay xoá các cụm đó trước khi gửi ra mọi kênh (Zalo, Telegram, Messenger, hòm thư, nhắc việc, kết quả việc nền) và trước khi ghi vào lịch sử. Chữ Hán bình thường giữ nguyên. Câu trả lời chỉ toàn rác thì tính là lượt lỗi, không gửi gì cho khách.
- **Cài trên Hostinger hết bị chặn do quá 32.768 ký tự:** file compose cho Docker Manager nay ngắn hơn một phần tư (bớt ghi chú, giữ nguyên thiết lập), nên hPanel vẫn nhận kể cả khi bạn sửa thêm tên miền trong khung soạn. Với dự án tạo từ bản cũ: vào Docker Manager, Compose, URL, dán lại link cài rồi Deploy với đúng tên dự án cũ, dữ liệu không mất.
- **Cài từ Chợ ứng dụng không còn dừng ở bước tải với lỗi 404:** token GitHub đã lưu mà hết hạn thì GitHub trả 404 như thể không có tệp. Giờ Naota hỏi lại một lần không kèm token, vì tệp trong Chợ ứng dụng là công khai.
- **Ảnh kèm lời nhắn do agent gửi qua Zalo không còn mất khỏi hộp thư Chatbot.** Trước kia nếu trong 15 phút trước đó có một lần gửi ảnh bị hỏng hay chưa có hồi âm, vòng đọc Zalo tưởng ảnh tiếp theo của tài khoản là tiếng vọng của ảnh cũ nên bỏ qua. Khách vẫn nhận tin (ví dụ ảnh bill kèm chi tiết đơn), nhưng hộp thư thiếu dòng đó. Nay ảnh có lời nhắn luôn được ghi vào hộp thư, và lần gửi ảnh hỏng không để lại bản ghi treo nữa.

## [1.90.0] - 2026-12-02
### Thêm mới
- **Khung Bàn với Agent có nút + để gắn ảnh và file.** Agent đọc file xong mới trả lời. Bạn cũng dán ảnh thẳng vào ô được, và tin đã gửi vẫn kèm file sau khi tải lại trang.
- **Bảng Thông tin tách số điện thoại và email của khách ra hai dòng.** Dòng email có dấu @, dòng nào cũng có cây bút để sửa ngay tại chỗ. Khách gửi email sau thì số điện thoại không còn bị ghi đè.
- **Dừng Agent khi đang dở.** Lúc Agent đang trả lời, nút Gửi chuyển thành nút Dừng màu đỏ. Bấm vào là Agent dừng ngay, và lần hỏi kế tiếp Agent đọc lại hết cuộc chat với khách.
- **Bot Fanpage nhắn riêng cho người bình luận**: bật ở thẻ Page (chỉ áp khi bot tự trả lời công khai bình luận đó), bot được gửi cho người bình luận một tin nhắn riêng qua Messenger hoặc Instagram, ví dụ lúc họ xin link hay thông tin. Tin nhắn riêng không bao giờ hiện công khai. Theo luật của Meta, mỗi bình luận chỉ được một tin, và tin đó nằm trong Hộp thư giống lúc chủ bấm "Nhắn riêng". Mặc định tắt.
### Sửa lỗi
- **Thẻ Naota Core ở trang Cộng sự không còn đè chữ lên giờ khi kéo cột hẹp.** Nhãn Hệ thống tự thu gọn, chật quá thì nhường chỗ để giờ luôn đọc rõ như các trợ lý khác.
- **Nút A.I. trả lời đọc hết cuộc chat.** Nếu bạn hoặc bot đã nhắn sau tin cuối của khách, bản nháp sẽ nối tiếp từ tin mới nhất của cuộc chat, không trả lời lại tin cũ của khách như thể khách vừa nhắn.
- **Bỏ bản nháp mà không mất câu lệnh.** Câu lệnh bạn đã gõ cho A.I. trở về khung nhập (khi khung đang trống), để bạn sửa rồi bấm lại liền.
- **Dòng công cụ dưới câu trả lời mặc định tắt.** Trên Telegram, Zalo, Discord, Slack và các kênh chat của bạn, mỗi tin không còn dòng "⚙ Chạy lệnh · 12s" bên dưới, trừ khi bạn bật lại ở trang Kênh.
- **Bot trả lời bình luận không còn nói là đã nhắn riêng.** Khi Trang chưa bật nhắn riêng cho bot, bot được dặn không bao giờ nói đã gửi gì qua Messenger, chỉ mời khách nhắn tin cho Trang.
### Cải thiện
- **Thẻ Tin gửi khách trong Bàn với Agent gửi đi được ngay.** Sửa chữ trong thẻ rồi bấm Gửi khách, không cần chép sang ô trả lời. Gửi xong, thẻ mờ lại, có dấu Đã gửi khách và giờ gửi.
- **Nút Nhắn riêng dưới bình luận mở thẳng khung chat riêng.** Dù chưa có chat riêng, khung vẫn chuyển sang chat riêng với người đó, ghi rõ chưa ai nhắn riêng (bạn hay A.I. đều chưa), và có ô gõ tin đầu tiên, tách riêng với ô trả lời bình luận. Mũi tên ở đầu khung đưa bạn về lại bình luận.

## [1.89.0] - 2026-12-02
### Thêm mới
- **Bot biết gọi khách là anh hay chị nhờ ảnh đại diện.** Lần đầu bot trả lời một khách ở chat riêng trên Zalo OA, Messenger, Instagram hay Zalo cá nhân, một bộ não xem được ảnh nhìn ảnh đại diện một lần và chỉ ghi lại giới tính, độ tuổi và cách gọi. Bot dùng phỏng đoán đó khi chưa có gì chắc hơn, không nhắc tới ảnh với khách. Ảnh là logo, phong cảnh hay nhiều người thì bot vẫn gọi "anh/chị". Tắt bằng `NAOTA_AVATAR_HINT=0`.
- **Gói trong Chợ ứng dụng giờ thêm được kết nối đăng nhập bằng quét QR**, như Zalo cá nhân. Trước đây chỉ Zalo có đường này, gói nào muốn làm tương tự phải vá thẳng vào Naota và mất sau mỗi lần cập nhật.
- **Màn quét QR của gói hiện cảnh báo trước khi hiện mã.** Một câu rủi ro ngắn, danh sách cảnh báo đầy đủ trong nút (i), và phải tích "đã đọc" thì mới bấm hiện mã được. Đóng hộp giữa chừng là Naota dừng luôn lượt đăng nhập.
- **Gói có sẵn bản tiếng Anh** cho tên, mô tả, hướng dẫn và cảnh báo của kết nối, nên ai dùng giao diện tiếng Anh cũng đọc được.
- **Form thêm tài khoản của kênh từ gói Chợ ứng dụng có nút Mở Kết nối**, cạnh ô chọn tài khoản đã nối ở trang Kết nối, giống thẻ Zalo cá nhân. Thiếu tài khoản thì bấm sang nối một lần ở đó, không phải dán lại khoá.
### Sửa lỗi
- **Form kênh của các gói Chợ ứng dụng và API nội bộ không còn hiện thừa ô token kiểu Telegram** ("Dạng 123456789:AbC-xyz" kèm nút Kiểm tra).
### Cải thiện
- **Hộp thư chỉ tải lại khi có gì mới.** Trước kia cứ 5 giây trang Hội thoại lại tải lại danh sách và cuộc chat đang mở, dù không có gì thay đổi. Nay server báo ngay mỗi khi một cuộc chat đổi (tin khách, tin bot, gắn nhãn, ghim, ẩn, đổi tên...), và trang chỉ tải đúng lúc đó, trên mọi kênh: Zalo, Zalo OA, Messenger, Threads, Telegram, Slack, WhatsApp, WeChat, Lark và API. Vẫn còn một lần làm mới dự phòng mỗi phút. Khi mất kết nối, trang trở lại nhịp 5 giây như trước.
- **Ô Kiểm tra page trong form kênh gọn và đẹp hơn:** ô chọn page cùng kiểu, cùng chiều cao với các ô nhập; bấm Kiểm tra page mà ra đúng một page thì tự chọn luôn. Trên điện thoại tên page hiện đủ, nút Kiểm tra page nằm trên ô chọn.
- **Đoạn hướng dẫn dài của form kênh từ gói** gập vào nút (i) cạnh tiêu đề, không còn nằm dưới các ô.

## [1.88.0] - 2026-12-02
### Sửa lỗi
- **Việc Auto chạy được khi bộ não việc nền là ChatGPT (Codex).** Trước đây mục tiêu dừng ngay với lý do "còn công cụ native" và chưa gọi model lượt nào. Giờ Naota chạy Codex ở chế độ chỉ chữ: tắt công cụ chạy lệnh, web, ghi file, không MCP, sandbox chỉ đọc. Lời khuyên trên thẻ việc cũng nêu ChatGPT là một lựa chọn chạy được.
- **Nút thu khung chat lúc đang mở file lại bấm được.** Trước kia dải mục lục ở mép phải che lên nút này, rê chuột vào là mục lục bung ra nên bấm trượt. Nay nút nằm phía trên dải mục lục, rê vào không mở mục lục nữa.
- **Trình duyệt hết tự điền vào ô tìm hội thoại.** Trước kia Chrome có thể điền tên đăng nhập đã lưu vào ô tìm ở cột trái, làm danh sách bị lọc và mỗi dòng hiện một đoạn trích thay vì tên hội thoại. Nay mở trang là ô tìm luôn trống, danh sách hiện đủ tên như bình thường.
### Cải thiện
- **Thẻ việc Auto kẹt vì bộ não việc nền giờ nói rõ cách gỡ.** Thẻ ghi cần đổi sang Claude Code hoặc một API, có nút **Đổi bộ não** mở thẳng trang Models và nút **Thử lại** chạy lại việc thật.
- **Việc kẹt không gỡ được thì Naota tự đóng sau 3 ngày**, kèm một tin báo trong chat. Thẻ ghi trước điều này để bạn biết.
- **"Giao kiểm chứng" đổi thành "Nhờ kiểm tra lại".** Nút vẫn có trên mọi việc như trước.
### Bảo mật
- **Lượt chỉ chữ chạy trên Codex hết giữ shell.** Trước kia lượt phán xử nhóm, chính sách trả lời và các lượt đọc chữ người lạ trên Codex chỉ bị gỡ MCP. Nay chúng dùng chung công thức chỉ chữ đã được kiểm của lượt nhóm.

## [1.87.0] - 2026-12-01
### Thêm mới
- **Bàn với Agent ngay trong cuộc chat.** Trang Hội thoại có thêm tab "Bàn với Agent" ở cột phải (kèm nút mở nhanh ở đầu cuộc chat). Ở đây bạn hỏi Agent đứng sau bot nên xử lý khách thế nào, nhờ soạn tin, hoặc dạy bot. Agent đã đọc trước cuộc chat và hồ sơ khách. Khách không nhìn thấy phần này.
- **Chạm một lần là tin Agent soạn vào ô trả lời**, còn người bấm Gửi vẫn là bạn. Bài học bạn dạy có thể lưu cho mọi khách (bot áp dụng từ tin sau, hiện trong mục Đã học của Agent) hoặc chỉ cho khách này (bot chỉ dùng trong cuộc chat đó, xem và bỏ ở bảng Thông tin), và có Hoàn tác.
- Mỗi khách có cuộc bàn riêng, mở lại khách là thấy lại cuộc bàn. Agent cũng tự học từ những cuộc bàn này giống mọi cuộc chat riêng.
- **Hộp thư hiện đúng logo và tên của từng sàn.** Cuộc chat đi qua một kênh của gói Store giờ mang logo Shopee, Lazada, LINE, Bluesky, Reddit... và tên chuẩn như "TikTok Shop" ở danh sách hội thoại. Logo do gói khai, đã lọc an toàn; mạng có sẵn logo trong Naota thì giữ logo gốc.
### Sửa lỗi
- **Khung Nhắn riêng của hội thoại bình luận có lại nút A.I. trả lời.** A.I. soạn tin riêng gửi đúng người bình luận (theo lệnh bạn gõ, hoặc tự soạn nếu ô trống) rồi đặt vào ô cho bạn xem trước khi gửi. Tin không bị viết theo kiểu trả lời công khai dưới bài.
- **Việc Claude hay ChatGPT gửi qua Naota Gate giờ mở hội thoại mới.** Trước đây tool gửi bắt buộc phải chọn một hội thoại có sẵn, nên AI bên ngoài lấy luôn hội thoại mới nhất và tin chen vào khung chat đang mở dù không liên quan. Nay việc mới tự mở một hội thoại riêng có tên; chỉ khi bạn chỉ đúng hội thoại nào thì mới gửi vào hội thoại đó.
- **Hội thoại bình luận mang tên khách**, và mỗi bình luận hiện tên người viết. Mỗi bình luận có nút Trả lời (đáp ngay dưới bình luận đó) và Nhắn riêng (mở chat riêng với khách, không ghi chung vào hội thoại bình luận nữa).
- **Kênh Hộp thư cài từ Store chạy ngay, không cần khởi động lại Naota.** Trước đây tin khách của kênh vừa cài bị Hộp thư bỏ qua và bot tạo trên kênh đó bị lưu nhầm thành bot Telegram, cho tới lần khởi động lại.
### Cải thiện
- **Khung Bàn với Agent dùng đúng avatar của agent.** Ở đầu khung và bên mỗi câu trả lời nay là avatar của agent gắn với bot (hình đã chọn hoặc ảnh tự tải lên ở trang Cộng sự), thay cho icon của bot.
- **Để mở Hộp thư tốn ít dữ liệu mạng hơn.** Lần tự làm mới mỗi 5 giây không còn tải lại danh sách kênh và logo các mạng, vì chúng chỉ đổi khi cài hoặc gỡ gói. Khi mở trang hay đổi bộ lọc thì vẫn tải đủ.

## [1.86.0] - 2026-12-01
### Thêm mới
- **Trợ lý ở trang Cộng sự tự thả cảm xúc vào tin của bạn**, như người thật bấm giữ tin, khi tin đáng có (cảm ơn, khen, tin vui buồn, câu đùa). Emoji hiện ngay dưới tin của bạn và vẫn còn khi tải lại trang.
- **Cộng sự dùng được nhiều project.** Ở tab Lịch sử của từng cộng sự có thanh project giống hệt trang Trò chuyện: lọc, tạo, ghim, đổi tên, sắp xếp, và chuyển cuộc chat vào project.
- **Chat mới vào đúng project đang chọn.** Cộng sự vẫn giữ vai và giọng riêng, lại nhận hướng dẫn, tài liệu, repo GitHub và phần đã học của project ngay từ tin đầu tiên. Trên khung chat có chip tên project, bấm vào sẽ mở khung Hướng dẫn và Tài liệu.
- **Trợ lý trong team tự thả cảm xúc vào tin của bạn và của đồng đội**, như người thật bấm giữ tin. Bộ phán xử quyết định ai thả, thả gì, ngay trong lần chấm nói/chờ/im vốn đã chạy, nên không tốn thêm lượt model.
- **Mỗi tin chỉ có tối đa 2 trợ lý thả emoji**, chỉnh được ở bảng giới hạn của team (đặt 0 là tắt). Lịch sử quyết định của mỗi trợ lý ghi rõ đã thả emoji gì.
- **Chỉ học từ cảm xúc của bạn.** Emoji do trợ lý thả không dạy bộ phán xử, không đánh thức ai, và không hiện như góp ý ở lượt sau của đồng đội.
### Sửa lỗi
- **Popup ở giao diện tối nay đặc hẳn.** Bảng chọn kênh Chatbot, menu, ngăn kéo và bảng kéo lên không còn để lộ chữ mờ của trang bên dưới.
- **Chấm màu tự chọn (vòng cầu vồng) nằm thẳng hàng với các ô màu khác.** Trước kia ở bộ chỉnh avatar của trợ lý, chấm này thấp hơn ô đen, ô trắng khoảng 10px, còn dòng "Mã màu" bên dưới vỡ bố cục và chữ bị nhỏ đi. Nay cả hai nằm đúng chỗ, bộ chỉnh đặt trong khung nào cũng vậy.
### Cải thiện
- **Số đếm cạnh mỗi project là của đúng danh sách đang xem.** Trang Trò chuyện chỉ đếm chat của Naota, lịch sử cộng sự chỉ đếm chat của cộng sự đó. Mỗi nơi nhớ project đã chọn riêng.
- **Nhìn dễ hơn.** Bảng chọn kênh trên trang Chatbot dùng đúng logo Zalo, và mỗi kênh có dải tiêu đề riêng, tách khỏi danh sách nick. Trên điện thoại, nút mục lục ≡ của cộng sự nằm chung hàng với tên, hết đè lên tin nhắn đầu.
- **Trợ lý thả cảm xúc lên tin nhắn hiện giống Zalo.** Chip dài "emoji + tên" dưới bong bóng được thay bằng một viên nhỏ ở mép bong bóng, gồm emoji và số người thả. Rê chuột vào viên (trên điện thoại thì chạm) sẽ hiện một thẻ gọn, mỗi dòng là một emoji kèm tên trợ lý. Áp dụng cho cả trang Trò chuyện lẫn trang Nhóm.

## [1.85.0] - 2026-12-01
### Thêm mới
- **Dòng trạng thái ở trên cùng.** Viên "đang chạy ngầm" chuyển từ phía trên khung nhập lên khoảng trống giữa thanh trên cùng, kéo dài hết dòng, ở trang nào cũng thấy. Bấm vào là danh sách việc thả xuống, mỗi việc một dòng. Việc bị kẹt có tam giác vàng, kèm nút bật tự vận hành ngay tại chỗ.
- **Tin mới trượt xuống phủ dòng đó vài giây,** chỉ có chữ, bấm vào là mở. Chỉ tin cần bạn mới trượt. Kết quả của hội thoại đang mở thì không trượt, vì nó đã hiện trong khung chat. Từ 3 tin trở lên thì gộp thành một dòng.
- **Lịch hẹn có đếm ngược.** Từ lúc nhắc cho tới lúc bắt đầu, dòng sẽ hiện "Họp nhóm K9 · 19:30 · còn 12 phút". Bấm vào nhắc nhở của Việc của tôi là mở đúng việc đó.
### Sửa lỗi
- **Máy Windows lại đăng nhập được Claude Code.** Bấm **Kết nối Claude** hết báo "Máy này không chạy được bước lấy token tự động": trên Windows, nút này đăng nhập claude.ai đầy đủ, với tài khoản phụ cũng thế. Vẫn dán được token dự phòng bằng nút **Dán token**.
- **Claude Code cũ tự được cập nhật lúc đăng nhập.** Máy còn Claude Code cũ hơn 2.1.126 thì thẻ báo dòng vàng, và bấm Kết nối Claude là Naota cập nhật trước rồi mới đưa link, kể cả khi tắt tự cập nhật mỗi ngày.
- **Claude Code quá cũ không còn làm thẻ kẹt ở "Chưa đăng nhập".** Nếu không hỏi được trạng thái, thẻ báo là chưa kiểm được chứ không báo nhầm đã đăng xuất.
- **Bước 1 lỗi vẫn có đường ra.** Khi đăng nhập claude.ai không thành, cạnh lời báo có nút **Dùng token thay**, và Claude Code vẫn chạy được.
- **Việc nền chạy bằng ChatGPT đọc ghi được file trên VPS cài thẳng (không Docker).** Ubuntu 24.04 chặn rào sandbox riêng của Codex y như trong Docker, nên mọi lệnh đọc ghi file của nó đều hỏng. `install.sh` nay chạy thử rào đó, và chỉ khi rào hỏng mới ghi `NAOTA_CODEX_SANDBOX=off` vào `.env`, kèm lời nói rõ đánh đổi. Giá trị bạn đã tự đặt thì giữ nguyên.
- **Cài Naota trên Windows không còn dừng ở bước 4 với lỗi "Failed building wheel for cryptography".** Thư viện cryptography giờ chỉ có bản dựng sẵn cho Python 64-bit, nên máy có sẵn Python 32-bit hay bản ARM thì bước cài thư viện luôn hỏng, chạy lại Setup cũng vậy. Setup nay chỉ nhận Python 64-bit: máy chỉ có bản khác thì cài thêm Python 3.12 64-bit riêng cho Naota (bản cũ để nguyên), và tự dựng lại thư mục `.venv` hỏng từ lần cài trước. Cài thư viện, cả lúc cập nhật, cũng ưu tiên bản dựng sẵn.
- Với chat riêng chưa có tên, Hộp thư tự lấy tên hiển thị từ hồ sơ Zalo, kể cả lúc khách chưa nhắn lại.
### Cải thiện
- **Chuông thông báo gộp một danh sách, có nút lọc.** Bỏ ba tab Của tôi, Tin tức, Bộ lọc. Tin xếp theo Hôm nay, Hôm qua, Trước đó; bấm "Tất cả" để xem riêng Cần bạn xử lý, Kết quả việc, Nhắc hẹn hoặc Tin từ Naota, mỗi loại kèm số tin chưa đọc.
- **Mỗi tin một cột, chữ chạy hết bề ngang,** dễ đọc trên điện thoại. Loại tin chỉ là một chấm màu nhỏ: đỏ cần bạn, xanh lá kết quả, xanh dương nhắc hẹn, tím tin từ Naota. Tin cần bạn có nút chính ngay trên thẻ, như "Trả lời khách".
- **Nút ⋯ trên mỗi tin** gom các việc phụ: đánh dấu đã đọc, "Tin này có ích", "Không cần báo loại này" (Naota Core vẫn học từ đó), xoá. Tin Naota Core đã lọc bớt và cài đặt bộ lọc nằm cuối menu lọc. "Đọc hết" đọc đúng loại đang xem.
- **Thông báo "rào sandbox của Codex không khởi động được" chỉ đúng cách sửa.** Câu cũ chỉ bảo "đặt biến môi trường" và gọi mọi máy là container. Câu mới nói thêm dòng nào vào tệp `.env`, khởi động lại Naota, và tắt rào thì đánh đổi gì. Tài liệu cũng bỏ lời dặn sai "chạy ngoài Docker thì để auto".
- **Chuông chỉ còn biểu tượng** ở mọi màn hình, nhường chỗ cho dòng trạng thái.

## [1.84.0] - 2026-11-30
### Thêm mới
- **Biết sớm khi kết nối Facebook sắp hết hạn.** Thẻ kết nối Facebook Trang và Meta Ads nay ghi đăng nhập còn dùng được đến ngày nào. Khi còn dưới 7 ngày, chuông báo một lần và thẻ có sẵn nút Kết nối lại, không để các công cụ bỗng dưng báo lỗi.
- **Thẻ Muse cho phép gõ thêm tên model.** Muse Gateway chạy được cả model không nằm trong danh sách nó công bố, ví dụ `muse-wonder-1.0`. Mở menu thẻ Muse, chọn Muse Gateway, gõ tên model (ngăn bằng dấu phẩy) rồi lưu, model sẽ hiện ngay trong ô chọn model.
### Sửa lỗi
- **Đồng bộ brain lớn lên GitHub hết bị cắt ở 30 giây.** Những bước git chạy trên cả cây thư mục nay được tới 15 phút, nên lần đồng bộ đầu của brain nhiều file chạy xong. Nếu vẫn quá giờ, lỗi ghi rõ bước nào và cần làm gì.
- **Sao lưu nhẹ hơn.** Thư mục tạm (tmp, temp, node_modules, cache) và bản chép skill trong `.claude/skills` mà Naota tự dựng lại từ `skills/` không còn được đẩy lên. Skill cũ chỉ nằm ở `.claude/skills` vẫn được sao lưu.
- **Nhóm cần duyệt không còn bắt bạn duyệt những file Naota tự ghi.** Lượt Naota tự lưu brain (tự học, đồng bộ GitHub) và cấu hình kết nối của Antigravity, Grok không còn bị tính là thành viên đã sửa file chạy mã. Ai khác sửa vào đó thì vẫn bị chặn như cũ.
- **"Cần bạn" hết đếm trùng.** Một việc nhóm đang đợi bạn chỉ hiện ở đúng cộng sự mà việc đó thật sự đợi, không nhân ra cho mọi thành viên.
### Cải thiện
- **Sao lưu lỗi hai lần liền thì chuông báo**, mỗi ngày một lần, có kèm lỗi mới nhất. Khi đồng bộ lại được, thông báo tự được đánh dấu đã đọc.
- **ChatGPT tự nhận kết quả Naota làm xong lúc nó đã thôi chờ.** Lần tới ChatGPT (hay AI nào nối qua Naota Gate) gọi bất kỳ công cụ nào của Naota, kết quả còn chưa đọc tự đi kèm, nên chủ không cần nhắn đúng câu "xem kết quả Naota" nữa.
- **ChatGPT chờ Naota lâu hơn trước khi thôi.** Mỗi lần hỏi kết quả chờ 45 giây thay vì 25 giây, và ChatGPT được dặn chờ tới khoảng 20 phút thay vì 10 phút, nên việc dài ít khi bị bỏ dở giữa chừng.
- **Chỉ đọc trang web thì duyệt một lần cho cả việc.** Ở nhóm cần chủ duyệt, khi chủ đã duyệt cho đọc một trang web công khai, các bước sau trong cùng việc đọc lại trang đó không cần hỏi lại. Thẻ duyệt ghi rõ "chỉ đọc, duyệt cho cả việc".
- **Việc làm thật vẫn phải duyệt từng lần.** Gửi tin, đăng bài, đặt đơn, sửa file hoặc chạy lệnh vẫn chỉ được làm một lần, ở đúng bước đã được duyệt.
- **Tin báo nghiệm thu không đạt nói rõ ràng hơn.** Tin kèm file kết quả, nêu tối đa ba chỗ chưa đạt và điều bạn cần quyết. Nếu máy đã tự sửa một lần mà vẫn không đạt, tin gợi ý gửi lại kèm một câu hướng dẫn.

## [1.83.0] - 2026-11-30
### Thêm mới
- **Khách nhắn từ quảng cáo Facebook thì Hộp thư hiện thẻ bài quảng cáo.** Đầu cuộc chat có ảnh và chữ của bài quảng cáo khách vừa bấm. Bấm thẻ để mở bài trên Facebook, bấm nút bình luận để xem các bình luận dưới đúng bài đó ngay trong Hộp thư. WhatsApp cũng có thẻ này.
### Sửa lỗi
- **ChatGPT (Codex) thấy lại đủ tool của Naota trên máy Windows.** Bản cài Windows đặt Codex ở thư mục riêng, mà Naota lại ghi cấu hình kết nối vào chỗ khác nên Codex và việc nhóm chạy bằng Codex không gọi được tool nào.
- **Truy cập từ xa bằng Tailscale trên macOS không còn báo nhầm "chưa đăng nhập".** Khi Naota chạy nền, ứng dụng Tailscale nay trả lời đúng trạng thái.
- **Kết nối Facebook Trang không còn hỏng sau vài giờ.** Khi Facebook từ chối cấp mã dài hạn, Naota báo rõ lý do ngay lúc kết nối thay vì lặng lẽ dùng mã chỉ sống 1-2 giờ.
- **Bot không còn hỏi lại "anh muốn lấy loại nào" khi khách đến từ quảng cáo.** Trước đây Naota chỉ biết tên quảng cáo trong trình quản lý (kiểu "Quảng cáo Lượt tương tác mới"), nay đọc nội dung bài quảng cáo và đưa vào mọi lượt trả lời của cuộc chat đó, kể cả khi bấm A.I. trả lời từ Hộp thư.
- **Tab Của tôi hết bị thông báo biến thành nhiệm vụ.** Trước kia webhook (đơn POS mới), bot khách (khách Messenger mới) và việc chạy nền "báo" bằng cách thêm việc dạng "Xử lý đơn mới..." vào tab Của tôi. Nay tab này chỉ nhận việc do chính bạn giao lúc chat. Tin cần báo thì vào chuông thông báo như thường.
- **Cộng sự chạy Muse dùng đúng model được chọn.** Trước kia lượt nào cũng bị ép về `muse-1`, nên cộng sự đặt `muse-wonder-1.0` không gọi được tool, và việc nhóm báo lỗi "bỏ qua tool bắt buộc".
- **Muse gọi tool ổn định hơn.** Khi Muse trả lời bằng một khối JSON trần ở cuối câu thay vì khối quy ước, Naota vẫn nhận ra lệnh gọi tool, miễn là tên tool nằm trong danh sách được cấp.
- **Thẻ Muse lấy danh sách model từ gateway**, nên gateway công bố model nào thì trang Model chọn được model đó.
- **Bot Zalo bị mất đăng nhập nay báo rõ "đăng nhập lại bằng mã QR".** Trước kia thẻ bot chỉ hiện một dòng lỗi cụt, dừng ở chữ "No", vì lý do thật nằm sau một dòng cấu hình dài nên bị mất.
### Cải thiện
- **Mức suy nghĩ mặc định giờ là High.** Thẻ model mới đấu vào, chat chính, việc nền, Naota Core và trợ lý chưa chọn mức đều nghĩ ở High, nên câu trả lời tốt hơn ngay từ đầu.
- **Mức Off cũ được nâng lên High một lần.** Off trước đây phần lớn là mặc định chứ không phải bạn chọn. Muốn nhanh hơn thì chọn lại Off ở chip Effort, Naota sẽ giữ nguyên lựa chọn đó.

## [1.82.0] - 2026-11-30
### Thêm mới
- **Bot chatbot gửi được ảnh sản phẩm lấy từ POS hay công cụ nguồn hàng.** Khi khách xin ảnh, bot tra sản phẩm trong công cụ đã nối rồi gửi ảnh công cụ đó trả về. Nếu không nguồn nào có ảnh, bot nói rõ là chưa gửi được ảnh, không hứa gửi sau. Bot chỉ gửi link ảnh do chính công cụ tra cứu hay tài liệu của công cụ đưa ra, và không bao giờ tải link khách từng gõ.
### Sửa lỗi
- **Tick "Đọc số liệu bài viết" ở Kết nối Meta không còn bị lỗi khó hiểu.** Facebook báo "Invalid Scopes: read_insights" khi app Meta chưa thêm quyền này. Nút (i) nay chỉ đúng từng bước thêm quyền trong app Meta, và Naota nhắc ngay dưới nút Đăng nhập khi gặp lỗi đó.
- **Thẻ hiện khi rê chuột lên avatar hết có số thừa ở góc dưới.** Số tin chưa đọc vẫn nằm trên avatar ở cột.
- **Thẻ Muse trên trang Model gọn gàng hơn.** Ô tên tài khoản và ô dán cookie trải hết chiều ngang thẻ, nút Kết nối Muse đặt bên phải, ngang mép trên ô cookie, giống các thẻ model khác. Trên điện thoại, nút này xuống dòng dưới.
- **Cuộc chat Zalo bật mã hoá đầu cuối không còn hiện chuỗi ký tự lạ.** Zalo chỉ cho app trên máy đã bật mã hoá đọc những tin này, nên Hộp thư nay hiện "Tin nhắn mã hoá đầu cuối: chỉ xem được trong app Zalo". Bot không trả lời những tin đó nữa và không báo nhầm "có người gọi A.I.". Tin đã lưu từ trước cũng được đổi lại khi Naota khởi động.
### Cải thiện
- **Tab Lịch sử và Công việc có chấm đỏ.** Lịch sử hiện chấm khi cuộc chat khác của cộng sự còn tin chưa đọc. Công việc hiện chấm khi có việc cần bạn.
- **Kết nối Claude nay gồm 2 bước nối tiếp.** Bước 1 đăng nhập claude.ai đầy đủ, nhờ vậy Gmail, Lịch, Drive... đã thêm trên claude.ai dùng được ngay. Bước 2 tự hiện ra để lấy token dài hạn làm dự phòng. Lúc này claude.ai đã đăng nhập sẵn, chỉ cần bấm Authorize.
- **Bỏ qua bước 2 thì vẫn được nhắc.** Thẻ có dòng vàng "Chưa có token dự phòng" kèm nút lấy token, chuông cũng nhắc một lần, để khi phiên đăng nhập hết hạn thì bot và việc nền không bị dừng.
- Trên Mac và Windows vẫn như cũ: chỉ có một đường vào là token.

## [1.81.0] - 2026-11-29
### Thêm mới
- **Trí nhớ cộng sự tìm theo nhu cầu.** Cộng sự có bộ nhớ lớn không còn nạp nguyên file vào mỗi lượt. Luôn nạp: phần mở đầu, mục "Luật chủ dặn", mục tên bắt đầu bằng "Luật" hay "Quy tắc", mục tên kết thúc bằng "(luôn nạp)", kèm một bản đồ những gì có trong trí nhớ. Phần còn lại và tài liệu đính kèm được tìm theo từng tin nhắn (chat riêng mọi engine, Telegram, CLI, bước quy trình, lượt nhóm), và trợ lý tự tra thêm bằng công cụ mới `naota_recall`. Trí nhớ 3 MB vẫn chỉ tốn khoảng 1.500 ký tự trong prompt, mỗi lần tìm dưới 40 mili giây. Bộ nhớ dưới 12.000 ký tự chạy y như cũ.
- **Học ngay khi ghi.** Mỗi đoạn trí nhớ mới được một model nền giá rẻ đọc ngầm một lần, ghi thêm câu hỏi mà đoạn đó trả lời và các cách gọi khác, nên hỏi bằng từ khác vẫn tìm thấy. Số lượt mỗi ngày có trần, và tắt được bằng `agent_recall.enrich: false`.
- **Tab "Đã học" của cộng sự** cho thấy trí nhớ đang được tìm theo nhu cầu, và cảnh báo khi phần luật luôn nạp đã dài quá, cần gộp lại.
### Sửa lỗi
- **Antigravity hết mất câu hỏi khi ngữ cảnh quá dài.** Trước kia cộng sự có bộ nhớ lớn (vài chục KB) chạy bằng Antigravity hay trả lời "yêu cầu bị cắt mất, gửi lại giúp em" dù câu hỏi rất ngắn, do `agy` cắt phần cuối của tin nhắn đầu, đúng nơi đặt câu hỏi. Nay với tin nhắn dài, câu hỏi mới nhất được chép thêm lên đầu, nên dù cắt thế nào model vẫn thấy và trả lời luôn.
- **Sửa bot thì thấy đủ mọi kênh đã nối.** Trước kia phần chọn kênh lúc tạo hay sửa chatbot chỉ hiện kênh của brain đang mở, nên không chọn được Fanpage hay bot nối ở brain khác. Nay brain nào cũng thấy hết các kênh. Kênh đang có bot khác trực vẫn hiện, nhưng mờ, kèm tên bot và brain. Khi tick một kênh của brain khác vào bot, kênh đó chuyển sang brain của bot, để hộp thư của brain đó thấy các cuộc chat bot đang trả lời.
- **Brain nào cũng thấy hết Fanpage đã nối.** Trước kia thẻ Facebook Messenger và Threads trên trang Kết nối chỉ hiện tài khoản của brain đang mở, nên mỗi brain thấy một Trang khác nhau. Nay mọi brain thấy chung một danh sách Trang, tài khoản Threads và app đã lưu. Trang nối mới vẫn được ghi theo brain đang mở.
- **Khung nháp ở Hội thoại gọn hơn.** Khi bạn ra lệnh cho Naota soạn câu trả lời, khung nháp trước đây chép lại nguyên văn lệnh ở dòng tiêu đề, trên điện thoại chiếm gần nửa màn hình. Giờ tiêu đề chỉ ghi "Naota soạn theo lệnh của bạn", lệnh gốc vẫn xem được khi rê chuột vào dòng này.
### Cải thiện
- **Chỉ mục trí nhớ của Naota cập nhật tăng dần.** Thêm hay sửa một ghi nhớ chỉ đọc lại đúng file đó thay vì dựng lại toàn bộ (5.000 ghi nhớ: từ 2,8 giây xuống 0,3 giây), và gõ không dấu cũng tìm ra chữ có "đ".

## [1.80.0] - 2026-11-29
### Thêm mới
- **Naota đọc được số liệu Fanpage và từng bài** (lượt xem, người xem, tương tác, lượt theo dõi, click) bằng Trang đã nối ở thẻ Facebook Messenger, không cần kết nối riêng. Cần tick "Đọc số liệu bài viết" khi nối Trang.
- **Supabase ở mức Chỉ đọc chạy được câu SELECT** nếu kết nối là máy chủ MCP chính thức của Supabase và có `read_only=true`. Câu ghi, nhiều câu cùng lúc hoặc hàm có tác dụng phụ vẫn bị chặn.
- **Naota trên Windows tự bật lại khi server chết hoặc treo.** Một tác vụ nền kiểm Naota mỗi phút, ba lần không trả lời liên tiếp thì khởi động lại, khoảng 3 phút là chạy lại.
- **Tắt chủ động thì watchdog đứng yên.** Sau `stop-naota.bat` nó chờ tới khi bạn bật lại, và cũng không chen ngang lúc đang cập nhật.
- **Không phải gõ lệnh:** máy đang bật "Tự bật Naota khi mở máy" tự có watchdog sau khi cập nhật, tắt mục đó thì watchdog cũng tắt theo. Gỡ hẳn bằng `naota-watchdog.bat uninstall`.
### Bảo mật
- **Kết nối MCP tự thêm ở mức Chỉ đọc hết chạy được tool đổi dữ liệu mang tên lạ** như `apply_migration`, `reset_branch`, `pause_project` (trước kia bị nhầm là tool đọc).

## [1.79.0] - 2026-11-29
### Thêm mới
- **Bấm vào thông báo "bot cần người thật" là mở ngay cuộc chat của khách** trên trang Hội thoại, không phải tự tìm trong khi khách đang chờ.
- **Bot nào cũng có ô "Câu khó ở chat riêng: im lặng và báo tôi"**, cả bot Messenger và Zalo OA. Trước kia chỉ bot có nhóm mới bật được ô này, và bấm Lưu form còn làm mất thiết lập.
- **Bot đợi khách nhắn hết rồi mới trả lời một lần** trên mọi kênh (Messenger, Zalo OA, Telegram, WhatsApp...), giống cách Zalo cá nhân đang làm. Khách bấm liền mấy nút trả lời nhanh thì chỉ nhận một tin gộp. Số giây chờ chỉnh trong form bot, mặc định là 5.
- **Có thể tắt dòng công cụ "⚙ ... · 12s"** dưới câu trả lời trên Telegram, Zalo và mọi kênh chat của bạn, chỉ bằng một ô ở trang Kênh.
- **Chatbot cho đổi tên cuộc chat ngay tại chỗ.** Dùng mục "Đổi tên" trong menu "...", hoặc nút bút chì bên cạnh tên ở khung Thông tin.
- **Tên đồng bộ hai chiều với Zalo.** Đổi tên nhóm trong Naota thì nhóm trên Zalo đổi theo, đổi tên khách thì Naota đặt tên gợi nhớ cho người đó trên Zalo. Sửa tên nhóm hay tên gợi nhớ trên Zalo thì Naota cũng tự đổi theo.
- **Nhóm Telegram cũng đổi được tên từ Naota** khi bot là quản trị viên. Kênh khác (Messenger, Zalo OA, Slack...) không cho đổi tên qua API nên tên chỉ đổi trong Naota, và vẫn tự theo khi kênh báo một tên mới.
### Cải thiện
- **Nút "Naota soạn" và "Gửi" chỉ còn biểu tượng,** rê chuột vào là hiện tên, cho khung chat gọn hơn.

## [1.78.0] - 2026-11-28
### Thêm mới
- **Kênh trong gói có logo riêng.** Gói nào khai `logo_svg` thì kênh hiện đúng logo trên trang Chatbot và Hội thoại. Logo được lọc sạch: chỉ giữ phần hình vẽ, bỏ script và liên kết ngoài.
- **Gói tự khai form thêm tài khoản.** Thay vì một ô token trơn, gói khai `TOKEN_FORM` gồm ô chữ, ô mật khẩu và danh sách chọn lấy từ gói. Mã bí mật có nút Tạo và Sao chép. Đường dẫn webhook không bao giờ chứa ô bí mật. Form này dùng cho cả lúc thêm mới và lúc sửa tài khoản.
- **Báo trước khi có thể trả lời hai lần.** Facebook và Instagram vốn đã có Messenger trả lời. Khi kênh của gói nối lại hai mạng này, các lựa chọn để trống sẵn. Chọn vào thì hiện cảnh báo rõ ràng, phải tích xác nhận mới lưu. Chưa xác nhận thì máy chủ cũng không cho lưu. Tài khoản cũ vẫn lưu lại bình thường, nhưng chuyển sang tài khoản khác trên mạng đã có kênh lõi thì vẫn cần xác nhận.
### Sửa lỗi
- **Lịch do việc nền tạo không còn chen vào cuộc trò chuyện chẳng liên quan.** Trước đây, khi một luồng việc nền (ví dụ xử lý đơn POSCake) tạo lịch nhắc trong lúc bạn đang chat chuyện khác, khung chat đó hiện các dòng "Đã tạo lịch · Hoàn tác", rồi tới giờ lại nhận cả thẻ "Nhắc hẹn". Giờ dòng "Đã tạo lịch" chỉ ghi những gì chính cuộc trò chuyện đó tạo, còn kết quả của lịch việc nền về hộp thư và Naota Core thay vì khung chat đang mở.
- **Lịch đã chạy đúng giờ hoặc đang tạm dừng thôi bị ghi là "Đã gỡ lịch".** Dòng này chỉ hiện với lịch do cuộc trò chuyện huỷ.
- **Số chưa đọc của cộng sự nay khớp với lịch sử hội thoại.** Trước kia chỉ cần mở một hội thoại của cộng sự là số trên thẻ mất hẳn, dù các hội thoại khác của người đó còn chấm đỏ. Chấm đỏ ở mục Cộng sự trên menu trái cũng không cho biết là cộng sự nào. Giờ số trên thẻ đếm đúng những hội thoại còn chấm đỏ, tính cả cộng sự đang mở.
- **Quy trình giờ cũng đếm số chưa đọc**, còn tab Cộng sự hoặc Quy trình sẽ hiện chấm đỏ nếu bên trong có hội thoại chưa đọc.
- **Cộng sự có tin chưa đọc được đưa lên nhóm "Chưa đọc"**, nằm ngay dưới nhóm đã ghim, hết bị khuất trong nhóm thu gọn hay ở trang sau. Khi bộ lọc đang giấu một mục chưa đọc, nút lọc sẽ có chấm đỏ.
- Hội thoại cộng sự đã xoá hoặc thuộc trang Coding cũ không còn làm sáng chấm đỏ của mục Cộng sự trên menu trái.
### Cải thiện
- **Thêm Fanpage không cần dán lại App secret.** Thẻ Facebook Messenger hiện các app đã dùng cho Trang đang nối. Bấm một app, để trống App secret rồi Đăng nhập Facebook là chọn thêm được Trang khác; Naota tự dùng App secret đã lưu. Danh sách chọn đánh dấu Trang đã nối và chỉ tick sẵn Trang mới, kèm hướng dẫn bấm Chỉnh sửa quyền truy cập khi Facebook chỉ trả lại Trang cũ.

## [1.77.0] - 2026-11-28
### Thêm mới
- **Mỗi trợ lý nhớ mức suy nghĩ bạn chọn khi chat.** Đổi mức suy nghĩ ở khung chat với một trợ lý là chat mới, và các chat chưa chọn mức riêng với trợ lý đó, cũng dùng mức này. Cửa sổ nào bạn đã chọn mức riêng thì giữ nguyên. Việc nền của trợ lý vẫn theo mức trong cài đặt.
- **Bấm một lần là quay về cài đặt của trợ lý.** Trong bảng chọn model, dòng "Theo model và mức suy nghĩ trong cài đặt của trợ lý" bỏ cùng lúc cả hai ghim.
- **Mỗi trợ lý nhớ model bạn chọn khi chat.** Đổi model ở khung chat với một trợ lý là trợ lý đó ghim luôn model ấy cho chat: mở chat mới hay quay lại chat cũ với trợ lý đều chạy model vừa chọn. Việc nền của trợ lý (nhắc hẹn, loop, Kanban, team, quy trình, bot) vẫn chạy model trong cài đặt. Bảng chọn model có dòng "Theo model trong cài đặt của trợ lý" để gỡ ghim.
- **Trợ lý mới tự được chọn model hợp việc.** Trợ lý tạo trong chat, cài từ Chợ ứng dụng, tạo ở trang Cộng sự hay trong nhóm chat mà để "Mặc định" thì Naota chọn trên thẻ đầu tiên trong Thứ tự dùng: việc nặng như code, dữ liệu, tài chính dùng model mạnh; marketing, bán hàng, chăm sóc khách dùng model vừa; dịch, ghi chú, nhắc lịch dùng model nhẹ. Claude chọn giữa Opus, Sonnet, Haiku; ChatGPT, Antigravity và Grok Build chọn trong đúng danh sách model của tài khoản. Dòng báo dưới câu trả lời ghi rõ model đã chọn, đổi lại lúc nào cũng được.
- **Chat dài quay lại sau hơn 1 giờ nghỉ không còn đọc lại cả mạch.** Bộ nhớ đệm của Claude Code và ChatGPT chỉ sống khoảng 1 giờ. Khi nó đã nguội và mạch cũ to gấp đôi trở lên so với một mạch mới mồi từ bản ghi hội thoại, Naota mở mạch mới và báo một dòng trong chat, đỡ được phần lớn số token phải ghi lại. Chat đang bật Giữ ấm bộ nhớ đệm thì giữ nguyên mạch.
- **Bảng "Vì sao tốn token (Claude)" có trên trang Mức dùng.** Số liệu lấy từ từng lượt gọi Claude Code đã lưu trên máy: bao nhiêu lần và bao nhiêu token mất do cache nguội, do đổi model giữa chat, và lượng token rơi vào các lượt có ngữ cảnh trên 200k. Khi cache nguội chiếm từ 5% token vào trở lên, mục Đề xuất sẽ cảnh báo.
### Cải thiện
- **Naota thấy đủ mọi skill.** Trước đây danh sách skill trong prompt chỉ chứa khoảng 20 skill (bộ não 44 skill thì 23 skill bị ẩn). Giờ prompt nêu tên mọi skill, gọn và cố định nên không làm mất cache.
- **Chọn skill theo trọn mô tả, không còn cắt 150 ký tự.** Mỗi lượt Naota chấm mọi skill theo câu bạn vừa gõ, rồi đưa vài skill khớp nhất kèm mô tả đầy đủ cho model. Đo trên hai bộ thử: chọn đúng 95-96%, cách cũ 23-64%.
- **Skill được viết mô tả dài tới 1.024 ký tự** theo chuẩn Agent Skills, nên skill lấy từ Anthropic hay kho khác giữ nguyên văn. Trang Kỹ năng chỉ báo "Mô tả dài quá" khi vượt 1.024.
- **Naota tự học cách bạn gọi skill.** Câu nào gợi ý bỏ sót mà sau đó skill vẫn được dùng thì lần sau nói tương tự là tìm ra ngay. Model cũng tìm được skill theo việc cần làm qua `naota_use_skill(find=...)`, tìm tool và `naota_code`. Phần thử mô tả skill (Duyệt đề xuất cải tiến skill) cũng chấm theo cách chọn mới.

## [1.76.0] - 2026-11-28
### Thêm mới
- **Trang Models có thẻ riêng cho Muse của Meta.** Vào "Kết nối thêm nhà cung cấp", chọn Muse, đặt tên, dán cookie của tài khoản rồi bấm Kết nối Muse. Muse nằm trong Thứ tự dùng giống ChatGPT hay Claude, có thể kéo làm dự phòng hoặc chọn làm Model việc nền.
- **Nhiều tài khoản Muse trên một thẻ.** Mỗi tài khoản một dòng: tắt, bật, dán cookie mới khi hết phiên, gỡ. Cần Muse Gateway chạy trên máy bạn hoặc trong Docker cạnh Naota.
- **Muse làm được việc nền.** Muse không tự gọi công cụ, nên Naota dạy nó gọi bằng chữ: đọc, ghi file trong bộ não và dùng các kết nối như mọi bộ não khác. Đây là đường không chính thức, tài khoản dùng kiểu này có thể bị Muse khoá.
### Sửa lỗi
- **Naota lại chạy được trên Windows dùng Python 3.15.** Máy Windows chạy Python 3.15 chết ngay lúc khởi động, nên nút Cập nhật tự lùi về bản cũ. Bản vá giữ cổng mở trên Windows giờ nhận đúng tham số mới của Python 3.15, và gặp một bản Python lạ hơn nữa thì tự đứng ngoài, server vẫn chạy bình thường.
- **Máy từng vá tay theo hướng dẫn vẫn cập nhật được như thường.** Trình cập nhật báo xung đột ở `server/accept_guard.py` thì bỏ phần sửa riêng trong file đó, rồi bấm Cập nhật lần nữa.
### Cải thiện
- **Cập nhật thất bại thì báo rõ lý do.** Khi bản mới không chạy lên được, trước lúc lùi về, trình cập nhật đọc log của đúng lần khởi động đó, chép các dòng cuối vào update.log và đưa dòng lỗi lên màn hình Cập nhật. Không còn chỉ báo chung chung "Bản mới lỗi".

## [1.75.0] - 2026-11-27
### Sửa lỗi
- **Kết nối thêm trên claude.ai (Gmail, Lịch, Drive...) dùng lại được khi Claude Code chạy bằng token dài hạn.** Token từ `claude setup-token` chỉ được Claude Code cho quyền gọi model, không kéo được kết nối claude.ai. Nay nếu máy còn phiên đăng nhập claude.ai đầy đủ, Naota chạy bằng phiên đó để có đủ kết nối, còn token giữ làm dự phòng: phiên hết thì lượt đó tự chạy lại bằng token, bot và việc nền không dừng. Thẻ Claude Code ở trang Models nói rõ kết nối claude.ai đang bật hay tắt, kèm nút Bật kết nối claude.ai để đăng nhập lại một lần.
- **Đăng nhập ChatGPT qua trình duyệt nay xin đủ quyền giống Codex.** Trước kia thiếu quyền dùng app và kết nối của ChatGPT, nên Codex không nhìn thấy chúng. Ai từng đăng nhập theo cách này thì đăng nhập lại một lần là đủ quyền.
- **Rời trang Việc hay trang Kỹ năng không còn sinh lỗi console.** Trang Việc đóng rồi thì bộ tự làm mới thôi chạy. Trang Kỹ năng hết lỗi khi khung hiển thị chưa xuất hiện trên màn hình.
- **NotebookLM hết bị văng đăng nhập sau vài giờ.** Phiên bạn dán vào nay nằm trong file riêng của kết nối, chỉ máy bạn đọc được, nhờ vậy cookie Google thay mới định kỳ vẫn được giữ. Kết nối hiện có sẽ tự đổi sang cách lưu này ở lần chạy kế tiếp, khỏi dán lại.

## [1.74.0] - 2026-11-27
### Thêm mới
- **Chọn mic và loa cho cuộc gọi.** Trong Cài đặt, mục Giọng nói, chọn mic và loa ngay cạnh nút Thử mic, Thử loa. Rút thiết bị đã chọn ra thì Naota tự dùng cái mặc định của máy. iPhone và Safari tự chọn loa nên chỉ có ô chọn mic.
- **Bot hỏi người phụ trách, sau đó báo lại cho khách.** Gặp câu chỉ người thật mới biết (giá, còn hàng không, lịch trống, ngày giao), bot gửi câu hỏi kèm một mã ngắn cho người phụ trách, rồi nói với khách là đang kiểm tra.
- **Người phụ trách trả lời xong, khách nhận ngay.** Chỉ cần trả lời vào tin của bot hoặc nhắn kèm mã, bot sẽ báo lại khách trong đúng cuộc chat, bằng giọng của bot, và lưu vào Hộp thư. Sau 24 giờ không ai trả lời thì câu hỏi hết hạn.
- **Form bot có chỗ chọn người phụ trách.** Ô mới này lấy từ các cuộc chat Zalo cá nhân hoặc Telegram bot đang trực. Bot phải ở mức Toàn quyền. Chưa chọn ai thì bot vẫn chạy như trước.
- **Bot nhớ là mình đang đợi khách trả lời.** Khi bot hoặc nhân viên hỏi một khách trong nhóm, dù cả tiếng sau khách mới đáp và câu đáp không có dấu hỏi (như "7kg e ơi"), bot vẫn hiểu đó là câu trả lời và cân nhắc để đáp lại.
- **Trên Messenger, Zalo OA và Telegram, bot nhắn thành nhiều tin ngắn,** giống cách đang làm trên Zalo cá nhân. Riêng bình luận dưới bài đăng vẫn chỉ một câu trả lời.
- **Đặt được thời gian giãn cách giữa hai lần báo chuông** trong form bot (chế độ Tự đánh giá). Bỏ trống là 10 phút, ghi 0 là lần nào cũng báo.
### Sửa lỗi
- **Bot nhớ đủ cả cuộc chat.** Tin nhân viên nhắn từ app Zalo OA, hộp thư Fanpage hay Hộp thư của Naota giờ bot đều đọc được, kể cả cuộc chat do nhân viên mở lời trước. Trước đây bot trả lời như chưa biết gì.
- **Hết gửi trùng.** Ở mọi kênh, ảnh, file hay câu trả lời nào đã gửi bằng công cụ trong lượt thì cuối lượt không gửi thêm lần nữa.
- **Không còn mất chuông báo chủ.** Khách nhắn thêm câu khó trong lúc chờ thì Naota gom lại báo một lần khi hết quãng chờ, kèm số tin và tin mới nhất, trừ khi bạn đã trả lời khách rồi.
- **Việc nền cần đến bạn thì hỏi, không âm thầm chạy lại.** Khi một bước quy trình kiểm mãi không qua, hoặc quy trình đang đợi bạn duyệt, nay sẽ thành câu hỏi trên trang Nhiệm vụ và ở chuông. Bạn trả lời xong là việc chạy tiếp.
- **Nhắc hẹn và loop tạo trong chat với trợ lý chạy bằng đúng model và mức suy nghĩ của trợ lý đó.** Lượt kiểm chứng của loop vẫn dùng model việc nền.
- **ChatGPT biết các mức suy nghĩ ngay sau khi Naota khởi động lại**, không phải đợi mở trang Models.
- **Naota trên Windows không ngốn CPU khi cổng nhận kết nối lỗi liên tục.** Mỗi lần lỗi Naota đợi một chút rồi mới thử lại.
### Cải thiện
- **Messenger báo khi tin của khách không về.** Page nhắn cho nhiều người mà Naota không nhận được tin nào của họ thì thẻ bot hiện cảnh báo: có thể Meta chỉ chuyển tin của người có vai trò trong app, cần xin quyền nâng cao cho pages_messaging. Cảnh báo tự tắt khi tin của một khách thường về tới.

## [1.73.0] - 2026-11-27
### Sửa lỗi
- **Từng cửa sổ chat có model và mức suy nghĩ của riêng nó.** Đổi ở một cửa sổ thì cửa sổ khác, trang Models hay file của trợ lý không bị đổi theo nữa. Chat riêng với trợ lý dùng mức của chính cửa sổ đó, chưa chọn thì lấy theo cài đặt của trợ lý.
- **Chọn model ở khung chat thôi làm xáo Thứ tự dùng.** Trước kia thẻ vừa chọn tự nhảy lên đầu và thành model chính. Nay thứ tự chỉ đổi được ở trang Models, và việc chỉ chuyển sang thẻ dự phòng phía dưới khi thẻ phía trên hết lượt.
- **Việc nền chạy theo đúng Thứ tự dùng.** Đầu tiên là model việc nền đã cài, hết lượt thì sang model chính, tiếp theo là dự phòng 1, 2... Trước kia model chính bị xếp xuống cuối cùng.
- **Thẻ nào hết lượt thì thẻ chạy thay dùng đúng mức suy nghĩ đã đặt riêng cho nó** ở trang Models, áp dụng trong chat, chat trợ lý, team và chatbot.
- **Trợ lý chạy tự động giữ nguyên mức suy nghĩ của mình.** Trước kia lượt team trên ChatGPT, Grok Build, Antigravity bỏ qua mức này. Bước workflow chạy model API thì tắt hẳn suy nghĩ. Chatbot thì lấy mức của thẻ model chứ không lấy của trợ lý.
- **Việc Kanban giao cho trợ lý nào sẽ chạy bằng model và mức suy nghĩ của trợ lý đó**, thôi chạy model việc nền ở mức "thấp".
- **Chat cũ với trợ lý theo model hiện tại của trợ lý.** Trước đây mỗi cuộc chat giữ model chụp lúc mở, đổi model ở cài đặt trợ lý không ảnh hưởng. Model bạn tự chọn trong một cửa sổ vẫn được giữ.
- **Lượt ChatGPT không còn trả về bong bóng rỗng không lý do.** Codex dừng giữa chừng hay báo lỗi rồi im thì Naota nói rõ; model trả lời rỗng thì Naota hỏi lại một lần, vẫn rỗng thì gợi ý đổi model.
- **Tài liệu Messenger:** chỉ đúng dấu hiệu khi app Meta chưa được quyền nâng cao (chỉ hiện tin Nhân viên, tên khách là một dãy số), có kèm mẫu hồ sơ xin duyệt `pages_messaging`.
- **Trên điện thoại, thanh nút của trang Cộng sự chỉ còn một dòng.** Nút "Hội thoại mới" bị bỏ vì trùng nút + ở đầu trang. Nút "Tài liệu & Đã học" thu lại còn hình cái ghim. Nút thu gọn bên phải hết bị rơi xuống một dòng riêng.
- **Nút + ở đầu trang mở cuộc mới cho đúng trợ lý đang chọn** nếu bạn đang ở trang Cộng sự.
- **Naota trên Windows không còn tự "mất kết nối" phải khởi động lại.** Trước đây một kết nối bị rớt giữa chừng, hay gặp lúc máy vừa thức dậy, làm máy chủ ngừng nhận kết nối mới dù vẫn đang chạy.
- **Dùng Grok đỡ bị khựng.** Lúc hỏi phiên bản Grok, cả ứng dụng thôi đứng hình mấy giây.
- **Trên Windows, khởi động lại vẫn giữ 5 file log mới nhất**, để có dấu vết khi cần dò lỗi.
- **Hội thoại Zalo OA trong Hộp thư hiện tên khách, không còn chỉ là mã số.** Trước đây chỉ cần một lần hỏi tên Zalo bị từ chối là Naota nhớ tên rỗng tới khi khởi động lại. Giờ Naota thử lại sau 10 phút, lấy tên từ lịch sử tin nhắn của OA khi Zalo không cho đọc hồ sơ khách, và tự điền tên cho các hội thoại cũ lúc bot khởi động. Tên chủ đã tự đặt thì giữ nguyên.
- **Cuộc chat mà Page hoặc OA mở trước (tin tự trả lời, tin chào, tin từ quảng cáo) giờ hiện tên khách thay vì dãy số.** Áp cho Messenger và Zalo OA. Những cuộc cũ còn hiện dãy số sẽ được tự điền tên lúc bot khởi động.

## [1.72.0] - 2026-11-26
### Sửa lỗi
- **Không bao giờ đăng một bài hai lần.** Bài có chữ giống hệt bài vừa lên cùng kênh, cùng trang trong 24 giờ thì Naota từ chối đăng lại, dù lệnh đến từ việc lặp, lịch hẹn hay khung chat. Đổi mỗi hashtag cũng vẫn tính là trùng. Bình luận và tin nhắn trả lời khách không bị chặn. Đăng hỏng thì đăng lại được ngay.

## [1.71.0] - 2026-11-26
### Thêm mới
- **Đi thẳng tới một cuộc trò chuyện trong Hộp thư.** Báo cáo nào có link `#ht=<mã hội thoại>`, bấm vào là mở đúng cuộc trò chuyện của khách, khỏi phải tự tìm.

## [1.70.0] - 2026-11-25
### Thêm mới
- **Ghim tin nhắn lên đầu cuộc chat, như Zalo.** Thanh ghim nằm trên khung chat ở trang Chatbot, Cộng sự và Trò chuyện; bấm một tin ghim là nhảy tới đúng tin đó. Trên điện thoại nhấn giữ tin để ghim.
- **Chọn bộ não mặc định cho Naota Gate** ở trang Kết nối, để ghi chép từ claude.ai hay ChatGPT không lạc sang bộ não bạn vừa đụng tới. Có nhiều bộ não thì AI bên ngoài hỏi bạn trước khi ghi.

### Sửa lỗi
- **Bấm Dừng là dừng hẳn:** tin gõ thêm trong lúc Naota đang trả lời không tự chạy thành lượt mới, tin vẫn nằm đó để gửi lại.
- **Nhiều cộng sự cùng làm chỉ còn một hàng**, và hết dải trống dưới ô nhập trên điện thoại.

## [1.69.0] - 2026-11-25
### Thêm mới
- **Gửi ảnh và file cho khách ngay trong hộp thư** bằng nút + ở ô trả lời, qua đúng kênh của khách (tối đa 25 MB mỗi file). Nhờ Naota trong chat "gửi khách bảng giá" là Naota lấy file trong bộ não gửi đi.
- **Cuộc bình luận Facebook và Instagram hiện bài viết gốc** ngay dưới đầu khung chat. Gói trong Chợ ứng dụng thêm được kênh hộp thư mới, màn cài nói rõ kênh được làm gì.
- **Naota nghe được tin thoại khi đọc lịch sử Zalo cá nhân.**

### Sửa lỗi
- **Bot Zalo bớt lỗi:** không gửi nhầm file làm việc, không im 10 phút sau câu trả lời dài, ảnh và tin thoại không còn thành file rỗng, Zalo OA xem được ảnh khách gửi. Thống kê không tính tin Naota tự gửi là trả lời tay, và Codex gọi được công cụ của Naota trở lại.

## [1.68.0] - 2026-11-25
### Cải thiện
- **Antigravity trả lời nhanh hơn hẳn.** Mỗi cuộc chat giữ sẵn một tiến trình và nối tiếp đúng mạch, nên từ lượt thứ hai chữ đầu về sau 2 đến 3 giây. Trong lúc chờ, bạn thấy model đang nghĩ gì, và từng bước ghi rõ việc đang làm.
- **Antigravity nhớ trọn cuộc chat dài**, kể cả file đã đọc và lệnh đã chạy ở các lượt trước.

### Sửa lỗi
- **Danh sách model ChatGPT lấy đúng tài khoản đang chạy,** và mở bộ chọn là tải lại danh sách mới.
- **Việc nền trung thực hơn:** kết quả trống không còn tính là xong, thẻ việc trong chat và trang Nhiệm vụ báo vàng khi kết quả chưa được kiểm, việc Team dừng báo lỗi khi kế hoạch ghi sai thẻ giao việc. Claude ít mở luồng mới không cần thiết.

## [1.67.0] - 2026-11-24
### Cải thiện
- **Naota khởi động lại nhanh hơn khoảng 13 giây.** Bản cài bằng Docker đã biên dịch sẵn mã, nên sau mỗi lần cập nhật không còn phải chờ lâu mới dùng được.
- **Lượt chat ngay sau khi Naota gom gọn một cuộc dài không còn phải chờ khởi động lại từ đầu.** Naota mở sẵn phiên mới ngay khi biết lượt kế sẽ cần. Tắt bằng `NAOTA_WARM_NEW_THREAD=0`.
- **Dashboard mở nhẹ hơn.** Mã của trang Cộng sự, trình sửa Skill và thẻ Messenger chỉ được tải khi bạn vào tới các trang đó, giảm khoảng 10% mã phải chạy lúc mở. Ba con số đếm ở màn chính cũng không tải cả danh sách agent nữa.
- **Naota ghi lại vì sao một lượt chat phải chờ lâu** (cuộc mới, vừa gom gọn, để yên quá lâu, đổi cấu hình), để lần sau sửa đúng chỗ chậm.

## [1.66.0] - 2026-11-24
### Thêm mới
- **Hẹn giờ đăng bài Fanpage bằng chính lịch của Facebook.** Bài chữ, bài một ảnh và album nhiều ảnh đều đặt được giờ hẹn. Bài sẽ chờ trong lịch Meta Business Suite của Trang, không phải đi qua hàng đợi của công cụ khác nữa. Giờ không kèm múi giờ thì tính theo múi giờ của bạn. Giờ quá sát (dưới 10 phút) bị chặn trước khi gửi, có nói lý do.
- **Xem bài đang chờ đăng bằng công cụ `fb_page_scheduled`.** Công cụ liệt kê các bài đã hẹn, xếp theo giờ đăng, để so với Sheet hoặc lấy id của bài cần huỷ hay cần sửa chữ.
- **Thông báo tự học từ cách bạn dùng.** Mỗi thông báo trên điện thoại được ghi lại là bạn bấm mở hay gạt bỏ. Loại nào bạn bỏ qua 5 lần liền, hoặc mở dưới 20%, Naota Core tự thôi cho rung và báo một dòng trong chat của nó. Hoàn tác được ở Bộ lọc của chuông. Tin khẩn không bao giờ bị tắt kiểu này.
- **Đặt giới hạn số lần rung trong ngày**, mặc định là 8, đổi trong Bộ lọc (5, 8, 12, 20 hoặc không giới hạn). Vượt mức thì tin không khẩn đợi bản tin, còn tin khẩn vẫn rung.
- **Bản tin gộp vào 11:30 và 17:30.** Những tin nên xem mà không gấp được gom lại rung một lần, chẳng hạn "5 tin đáng xem trong chuông: Kết quả việc 3, Gợi ý của trợ lý 2". Có thể tắt trong Bộ lọc.
- **Bộ lọc của chuông cho xem số liệu 7 ngày:** số lần rung, bao nhiêu phần trăm bạn đã mở, và loại tin bạn ít mở nhất.
### Sửa lỗi
- **Lưu được webhook Zalo OA.** Bấm Kiểm tra trên Zalo giờ nhận 200 dù Naota chưa có OA secret key (tin chưa ký vẫn bị bỏ, không tới bot), nên hết cảnh kẹt hai đầu: Zalo chỉ hiện khoá sau khi lưu webhook, còn Naota cần khoá mới tạo kênh.
- **Form Zalo OA và Messenger báo trước khi gặp địa chỉ .ts.net.** Địa chỉ Tailscale chỉ vào được từ trong tailnet, nên Zalo không gọi tới được (lỗi 408). Form ghi rõ là cần tên miền riêng hoặc Cloudflare Tunnel.
- **Ảnh khách gửi qua Zalo OA không còn thành tệp 0 byte.** Naota thử lại kiểu trình duyệt, thử ảnh thu nhỏ, và nếu vẫn không tải được thì giữ nguyên đường dẫn gốc của Zalo trong tin thay vì lưu một tệp rỗng.
- **Link khách gửi qua Zalo OA hết bị thất lạc.** Dù Zalo không đặt địa chỉ trong trường `url`, thẻ link vẫn được đọc, có cả tiêu đề và mô tả.
- **Chợ ứng dụng có bản mới thì chuông kêu thật.** Thông báo này trước bị bộ lọc mặc định "chỉ tin khẩn" xếp vào mục Đã lọc. Bấm vào thông báo giờ mở Chợ ứng dụng đúng nhóm "Có bản mới".
### Cải thiện
- **Thông báo hai dòng hữu ích hơn.** Dòng đầu nói kết quả kèm con số, dòng sau nói việc bạn cần làm, không có việc thì bỏ trống. Hết cảnh đoạn báo cáo bị cắt giữa chừng ở dòng thứ hai.
- **Câu trả lời chat mang tên cuộc chat thay cho chữ "Naota"**, dòng hai là câu kết luận chứ không phải câu mở đầu. Mỗi cuộc chat chỉ rung một lần trong 10 phút, và có nhóm "Câu trả lời chat" riêng trong Bộ lọc để hạ mức hoặc tắt.
- **Muốn là tin khẩn thì phải có lý do:** lỗi cần sửa, tiền, khách, câu hỏi đang chờ bạn, hoặc hạn chót. Thiếu lý do thì bị hạ xuống mức đáng chú ý. Việc nào tự nhận khẩn hơn một nửa số lần chạy sẽ bị lấy mất quyền khẩn.

## [1.65.0] - 2026-11-24
### Thêm mới
- **Nhắn "chạy lại CI" là Naota chạy lại các job đỏ của PR.** Naota theo dõi kết quả như mọi lần. Token GitHub cần quyền Actions là Read and write.
### Sửa lỗi
- **Chat bằng Codex không còn bỏ sót MCP bạn tự thêm vào Codex.** Các MCP khai trong `~/.codex/config.toml` (ví dụ Composio, Notion gắn thẳng vào Codex) vốn gọi được, nhưng ô tìm tool và danh sách kết nối của Naota không nhắc tới, nên model trả lời là chưa có tool. Giờ cả hai đều nêu tên chúng và chỉ cách gọi thẳng, giống connector của tài khoản Claude.
- **Nút tròn trên thanh Độ sâu suy nghĩ hết lệch lên.** Ở mọi cỡ, nút nằm giữa thanh và thẳng hàng với các chấm mốc.
- **Chat bằng Grok Build hay Antigravity không còn bỏ sót MCP bạn tự thêm vào hai CLI đó.** Các MCP khai trong `~/.grok/config.toml` hoặc `~/.gemini/config/mcp_config.json` (ví dụ Composio, Notion gắn thẳng vào CLI) vốn gọi được, nhưng ô tìm tool và danh sách kết nối của Naota không nhắc tới, nên model trả lời là chưa có tool. Giờ cả hai đều nêu tên chúng và nói rõ là gọi thẳng, giống Codex và connector của tài khoản Claude.
- **Đang đọc trên máy tính thì điện thoại không rung nữa.** Trước đây mỗi câu trả lời đều báo sang điện thoại, kể cả khi bạn đang xem đúng đoạn chat đó trên máy tính, nên vừa nói vừa chat là điện thoại báo liên tục. Giờ mỗi tab Naota báo cho máy chủ biết bạn đang xem chat nào: còn đang xem ở bất kỳ máy nào thì câu trả lời trong chat đó không đẩy thông báo tới máy nào cả. Bạn rời màn hình (ẩn tab, sang ứng dụng khác, không chạm chuột hay bàn phím 2 phút) thì thông báo hoạt động lại như cũ. Kết quả việc nền, nhắc lịch và tin khẩn vẫn báo bình thường.
- **Đang có lời nhắc mà dán ảnh vào khung chat thì chữ không còn đè lên ảnh.** Khi dải file đính kèm hiện ra và đẩy ô nhập xuống, chữ gợi ý màu xám cũng đi xuống theo.
- **Nhóm ở quyền "cần duyệt" chạy được trên ChatGPT (Codex) dù máy có MCP riêng của Codex.** Trước đây chỉ cần `~/.codex/config.toml` có một MCP ngoài Naota (ví dụ `node_repl`) là mọi bước Làm bị từ chối và bảo đổi sang Claude Code. Giờ Naota tắt riêng các MCP đó cho đúng lượt chạy, file cấu hình của bạn giữ nguyên, giống cách workflow vẫn làm.
- **Trên Codex, lượt chỉ có chữ của nhóm thôi báo "code-mode host is disabled".** Bản Codex mới vẫn đưa cho model công cụ chạy mã dù phần host đã tắt, model gọi thử rồi báo với nhóm là chưa đọc được cấu hình. Nay lượt chỉ có chữ tắt hẳn code mode.
- **Tìm tool không còn bỏ sót app nằm sau Composio.** Composio chỉ hiện vài tool chung (tìm, chạy, nối tài khoản), còn hàng trăm tool của Gmail, Notion, Slack, GitHub... nằm ẩn phía sau. Trước đây hỏi "gmail" thì Naota trả về Resend, hỏi "gửi tin slack" thì ra Zalo, rồi kết luận là chưa nối app. Giờ Naota đọc danh sách app bạn đã nối trong Composio, nhắc tên app nào thì đưa cổng Composio lên đầu kèm hướng dẫn gọi hai bước, và hỏi theo việc ("đọc email mới nhất") cũng được gợi ý app đã nối.
- **Connector gắn với tài khoản Claude được tìm theo việc cần làm, không chỉ theo tên.** Nay "Đọc email mới nhất" dẫn tới connector Gmail, "lịch hẹn tuần này" dẫn tới Google Calendar, còn một connector Composio trên tài khoản Claude sẽ khớp khi bạn nhắc tới Notion, Slack, GitHub...
### Cải thiện
- **Job CI đỏ mà GitHub không có log thì Naota tự chạy lại một lần.** Repo private hết phút Actions hay chạm hạn mức chi tiêu hay gặp cảnh này. Lượt sửa ghi rõ vì sao không có log, model không còn đoán bừa lỗi trong code.

## [1.64.0] - 2026-11-23
### Sửa lỗi
- **Thông báo chứa link hết tràn ra ngoài viền.** Trong chuông, thẻ chỉ hiện chữ của link chứ không in cả địa chỉ dài, chữ dài vẫn xuống dòng gọn trong thẻ.
- **Khung mức suy nghĩ hết lệch.** Chữ "Recommended" lên cùng hàng với mức đang chọn, không còn chừa một dòng trống dưới thanh trượt.
- Khi cuộn, danh sách model thôi hiện một dải chữ bị cắt ở phía trên ô tìm.
### Cải thiện
- **Trên điện thoại, khung chat chia thành hai dòng.** Dòng trên dành trọn cho ô chữ, dòng dưới là nút cộng, ghi âm và gửi. Máy tính vẫn để một hàng. Áp dụng cho chat chính, Nhóm và Hội thoại.
- **Thư mục đang ghim và repo GitHub chuyển lên khay nằm trên khung chat**, giống trong app Claude. Khay có hàng riêng, nên trên điện thoại ghim cả hai vẫn đọc đủ tên, không chỉ thấy icon.
- Phía dưới khung chat nay chỉ còn model, mức suy nghĩ và vòng hạn mức.
- **Trên điện thoại, model, mức suy nghĩ và vòng hạn mức lại tách thành 3 nút** giống máy tính, chữ nhỏ đi một chút để đọc đủ tên model. Mỗi nút bấm vào sẽ mở bảng riêng của nút đó.

## [1.63.0] - 2026-11-23
### Thêm mới
- **Claude Code kết nối bằng token dài hạn.** Thẻ Claude Code ở trang Models chỉ còn nút **Kết nối Claude**. Naota hiện link, bạn đăng nhập claude.ai rồi dán mã là xong. Token dùng được 1 năm, không bị đăng xuất giữa chừng nên bot và việc nền không còn dừng ngang.
- **Có nút Dán token** cho token tạo ở máy khác. Token được mã hoá khi lưu, không bao giờ gửi ra trình duyệt.
- **Tài khoản Claude phụ cũng dùng token dài hạn.** Nút **Thêm tài khoản** và **Đăng nhập lại** lấy token 1 năm cho riêng tài khoản đó. Mỗi lượt chạy dùng đúng token của tài khoản mình.
- **Nhắc trước khi token hết hạn.** Dòng tài khoản hiện ngày hết hạn. Trước một tuần, chuông nhắc mỗi ngày một lần, bấm **Lấy token mới** là xong.

### Cải thiện
- **Bỏ lựa chọn "Chạy bằng" trên thẻ Claude Code.** Muốn trả theo lượt bằng API key thì dùng thẻ **Anthropic (API)**. Máy đang đăng nhập kiểu cũ vẫn chạy bình thường và có nút **Chuyển sang token dài hạn**.
- **Số ngày còn lại làm tròn lên:** token vừa lấy hiện "còn 365 ngày".

## [1.62.0] - 2026-11-23
### Bảo mật
- **Mất mật khẩu không còn mở cửa cho người lạ tạo tài khoản.** Trang tạo tài khoản chỉ mở trên chính máy chạy Naota, hoặc trong 24 giờ sau khi chạy công cụ đặt lại. Lưu cài đặt cũng không còn xoá được mật khẩu của chủ.
- **Nhật ký bảo mật ghi IP thật** của người truy cập qua Cloudflare, và ghi cả mỗi lần kết nối, đổi hay ngắt GitHub.

### Cải thiện
- **Hộp thư hiện rõ tin nào do AI, tin nào do người,** kèm icon và tên agent trên mọi kênh.
- **Kiểm tra GitHub bị lỗi thì hiện "Không kiểm tra được",** không còn báo nhầm "Chưa kết nối".

## [1.61.0] - 2026-11-23
### Sửa lỗi
- **Bot không còn gửi câu lỗi đăng nhập của model vào nhóm khách.** Khi model mất đăng nhập, khách không nhận gì, lượt đó chạy bằng model khác đã kết nối, còn chuông của bạn nhắc vào trang Models đăng nhập lại.
- **Model đăng nhập sau thật sự được dùng làm dự phòng.** Ví dụ Claude Code và ChatGPT cùng mất đăng nhập thì bot, việc nền và workflow chuyển sang Antigravity theo đúng thứ tự trên trang Models.
- **ChatGPT không còn tự đăng xuất** sau khi Naota tự làm mới mã đăng nhập.
- **Mic chép lời trên điện thoại ghi âm thật từ lần bấm đầu,** có sóng âm chạy như app ChatGPT.

### Cải thiện
- **Bấm dừng là có chữ gần như ngay,** không còn chờ Claude Code hay Codex viết lại. Khoá Gemini cũng nghe được mic chép lời.

## [1.60.0] - 2026-11-22
### Cải thiện
- **Linh vật mang dáng logo NAOTA**: ngôi sao cam của bản cũ thành ô vuông bo góc màu vàng NAOTA, ở trang Việc cần làm, con linh vật nép mép màn hình và thẻ Tặng sao. Máy đang để ngôi sao mặc định tự đổi sang hình mới sau khi cập nhật; ai đã tự chọn hình hay màu khác thì giữ nguyên. Ngôi sao vẫn còn trong Cài đặt > Linh vật nếu muốn chọn lại.

## [1.59.0] - 2026-11-22
### Thêm mới
- **Naota bấm nút và điền form được bằng cookie đã cất** (cần kết nối Playwright). Mỗi thẻ ở trang Cookies có công tắc riêng, cookie cũ vẫn chỉ đọc tới khi bạn bật. Chatbot khách không bao giờ dùng được trình duyệt đã đăng nhập.
- **Naota chạy được đoạn code chỉ đọc (`naota_code`)** để gọi nối nhiều tool đọc rồi chỉ trả kết quả, đỡ tốn token. Chạy cách ly, tối đa 40 lần gọi, tắt bằng `NAOTA_CODE_MODE=0`.
### Sửa lỗi
- **Việc nền không còn kẹt vì bước chỉ bạn làm được** (nghe kiểm, duyệt, tải file quá lớn). Các bước đó chuyển sang mục **Để lại cho bạn** trên thẻ việc, kèm chuông báo.
- **Bước của Team và việc Kanban tự chạy lại sau khi máy mất mạng chốc lát.** Gọi tool kèm tên nguồn không còn nhảy sang tài khoản khác, và link cài Hostinger gọn hơn để hPanel không từ chối.

## [1.58.0] - 2026-11-22
### Thêm mới
- **Chặn, Rời nhóm, Xoá ngay trong bảng Thông tin của cuộc chat**, giống menu "..." trên danh sách. Rời nhóm Zalo thì cuộc chat cũng được xoá khỏi Naota, và cuộc chat đã xoá không tự hiện lại nữa.
- **Bot có thể nhường khi nhân viên trả lời từ app Zalo OA hoặc hộp thư Trang.** Ghi số phút vào ô "Nhường khi bạn nhắn tay" là bot im chừng ấy phút rồi tự trả lời lại. Mặc định không nhường.
### Sửa lỗi
- **Bot Zalo cá nhân không còn nói "chưa có thông tin" sau khi bạn nhắn tay**, và chọn người cho bot trả lời giờ mở ngay danh sách nhắn riêng.
- **Facebook Trang dùng đúng mọi kết nối đang bật**, bỏ qua kết nối đang tắt. Nội dung webhook dài tới 5.000 ký tự, số ảnh bot gửi chỉnh được bằng `NAOTA_BOT_MAX_IMAGES`.

## [1.57.0] - 2026-11-22
### Cải thiện
- **Khung chat gọn một hàng như Claude.** Trong khung chỉ còn nút +, ô chữ, ghi âm và gửi. Model, mức suy nghĩ và vòng hạn mức xuống dưới khung bên phải; thư mục ghim và repo GitHub bên trái. Khung cũng nằm sát đáy màn hình hơn.
### Sửa lỗi
- **Nút X rõ ràng để bỏ repo**, ở khung chat, trong bảng chọn và ở trang Nhóm. Chạm nhầm vào dòng repo không còn bỏ mất nó, và repo vừa chọn không còn "nhảy về" cái cũ.
- **Vòng hạn mức gói hết kẹt đỏ sau khi đổi model.** Một model bị chặn riêng cũng không còn làm đỏ cả gói.
- **Câu trả lời dài lại báo về điện thoại** khi bạn không mở đúng cuộc chat đó.

## [1.56.0] - 2026-11-21
### Thêm mới
- **Kết nối Asana.** Trang Kết nối có thẻ Asana dùng MCP chính chủ bản V2: Naota tìm và đọc việc, dự án, hạn chót, tạo và cập nhật việc, thêm bình luận. Đăng nhập ngay trong dashboard, chạy được cả trên VPS.
- Phải tạo MCP app trong Asana một lần (mất chừng 5 phút), trên thẻ có hướng dẫn từng bước. Mức mặc định là Chỉ đọc.
- **Đồng bộ brain 2 chiều qua tài khoản GitHub đã đăng nhập.** Vào trang Tự học, bấm Kết nối GitHub, sau đó Tạo repo riêng tư hoặc Chọn repo có sẵn. Khỏi phải tự tạo token rồi dán URL.
- **Vừa nối xong là đồng bộ luôn và tự động bật.** Máy thứ hai chọn đúng repo đó là kéo được brain về.
- **Người đang dùng token riêng vẫn chạy bình thường,** kèm nút chuyển qua tài khoản GitHub đã đăng nhập để không phải lo token hết hạn.
- **Trang Tài khoản có dòng "Quên mật khẩu hiện tại?"** ngay dưới nút Đổi mật khẩu. Trên Windows và Mac, bấm vào là Naota mở thư mục cài đặt và chọn sẵn file reset, chỉ cần bấm đúp. Trên VPS, Docker, Hostinger thì hiện các bước đặt lại.
- **Trên Mac có file `reset-auth.command`**, làm y việc của `reset-auth.bat` bên Windows: xoá mật khẩu cũ để đặt lại từ đầu.
- **Hội thoại Claude Code và Codex tự lưu vào Naota.** Mỗi lượt xong, câu bạn gõ và câu trả lời cuối hiện trong Lịch sử dưới tên "Từ Claude Code: ..." hay "Từ Codex: ...", và vào vòng tự học.
- **Cài chỉ bằng một câu "ok".** Nối Claude Code hay Codex vào Naota Gate là nó hỏi có bật Naota Sync không; đồng ý là nó tự cài trên máy, không phải gõ lệnh hay chép token.
- **Không tốn hạn mức, không lo mất.** Naota không chạy model cho việc này, API key được che trước khi lưu, Naota tắt thì lượt chờ gửi bù sau. Token của nó chỉ lưu được hội thoại, không làm được gì khác.
### Sửa lỗi
- **Nhờ Naota tự sửa mã nguồn Naota không còn đỏ lỗi "không có quyền ghi vào vuongtex/naota" ở máy người dùng.** Trước đây mọi máy đều tải repo gốc về, sửa cả lượt rồi mới hỏng ở bước đẩy. Giờ máy không có quyền ghi thì Naota không tải, không sửa, mà viết sẵn một báo lỗi kèm hướng sửa và đưa link mở trang tạo Issue cho nhà phát triển. Bạn đọc lại, bấm Submit là gửi, không cần token hay quyền gì thêm.
- **Thẻ cookie Facebook đọc được trang trở lại.** Khi mở trang bằng cookie trên trang Cookies, Naota giờ gửi kèm các header điều hướng như trình duyệt thật (`Sec-Fetch-*`, `Accept`, `Upgrade-Insecure-Requests`). Trước đó Facebook trả lỗi 400 trước cả khi xét tới cookie, nên thẻ còn sống vẫn báo "lần gần nhất không tải được".
- **Chạy file reset không còn bật lại bộ cài đặt lần đầu** (giữ nguyên model, kênh, khoá API), và trên Mac, lần khởi động sau mật khẩu cũ không tự quay về nữa.
### Cải thiện
- Hai công tắc Tự động và Đồng bộ cả ảnh có tác dụng liền, khỏi bấm Lưu.
- **Trang Công cụ (Plugins) làm lại gọn như trang Nhiệm vụ.** Cột trái lọc theo trạng thái và nguồn, mục Tất cả là một danh sách liền xếp theo tên, công cụ của bạn và từ Chợ ứng dụng có tag riêng.
- **Mỗi dòng giờ chỉ gồm tên, một dòng mô tả, mức quyền viết bằng chữ dễ hiểu, và công tắc.** Bấm vào dòng sẽ thấy lệnh, phiên bản và nút Gỡ. Bấm Gỡ thì được hỏi lại ngay trên trang, có Hoàn tác.
- **Nút "Thêm công cụ" gom ba cách thêm:** Chợ ứng dụng, nhờ Naota tạo trong chat, cài từ tệp .zip. Nút "Cài từ tệp .zip" vẫn đứng riêng cạnh đó.
- **Trình duyệt và Bộ nghe offline dời sang mục "Phần mềm trên máy"**, nút Gỡ thôi tô màu đặc. Trên điện thoại, cột trái thành một hàng chip, còn nút + tròn nằm ở góc.

## [1.55.0] - 2026-11-21
### Cải thiện
- **Bot Messenger nhận ra khách đến từ quảng cáo nào.** Dù khách bấm quảng cáo "Gửi tin nhắn", bấm link m.me có mã hay dùng khung chat trên website, bot đều thấy tên quảng cáo hoặc mã link. Kể cả khi khách mở lại một cuộc chat cũ từ quảng cáo rồi mới gõ.
- **Video khách gửi, bot xem được** (cắt ra vài khung hình, nghe luôn lời nói nếu có key chuyển giọng nói), không còn chỉ nhận một đường link không mở nổi.
- **Sticker và nút thích (👍) được hiểu là cảm xúc**, bot thôi tải về rồi mô tả như một tấm ảnh. Trên Instagram, bot biết khi khách trả lời story hoặc nhắc tới tài khoản trong story.
- **Khi Messenger giới hạn tần suất hay gửi lỗi tạm thời, bot đợi rồi gửi lại**, câu trả lời không bị mất.
- **Bot Slack trả lời vào đúng thread.** Trước kia, đang trả lời câu hỏi ở một thread mà có người nhắn ở thread khác trong cùng kênh, câu trả lời có thể lạc sang thread kia. Nay câu trả lời nào cũng về đúng thread chứa câu hỏi.
- **Khách nhắn tiếp trong thread cũ vẫn được trả lời sau khi Naota khởi động lại**, không bị coi là người khác nói chuyện với nhau.
- **Hộp thư hiện tên kênh Slack** (ví dụ #sales), và bot báo ngay khi được thêm vào hoặc bị gỡ khỏi một kênh, giống Telegram. Chữ khách gõ như `a < b`, `@Kim`, đường link giờ tới Naota đúng như khách gõ.
- **Khi Slack giới hạn tần suất, bot đợi rồi gửi lại**, không bị mất nửa câu trả lời. App làm theo hướng dẫn cũ vẫn chạy được. Muốn hiện tên kênh thì dán lại manifest mới rồi cài lại app (docs/29-slack-whatsapp.md).
- **Với nhóm Telegram có chủ đề (topic), bot trả lời vào đúng chủ đề được hỏi**, không dồn hết về mục General. Trong nhóm, câu trả lời còn trích lại đúng tin được hỏi, đông người vẫn biết bot đang đáp ai.
- **Khách gửi một lúc nhiều ảnh thì bot đáp một lần**, xem hết cả bộ ảnh, không tách ra hai ba lượt trả lời nữa.
- **Bot đọc được cả video khách gửi** (cắt ra vài khung hình, nghe luôn lời nói nếu có key chuyển giọng nói). Vị trí, danh bạ, sticker và bình chọn khách gửi trước kia bị bỏ qua, nay cũng tới được bot.
- **Khi Telegram giới hạn tần suất, bot đợi rồi gửi lại**. Câu trả lời dài được cắt đúng chỗ xuống đoạn, video bot gửi xem được luôn trong chat.
- **Bot WhatsApp đọc được đơn hàng đặt từ catalog.** Trước kia khách bấm gửi giỏ hàng là bot bỏ qua cả đơn. Nay bot thấy từng sản phẩm, số lượng, tổng tiền và lời nhắn đi kèm. Danh bạ khách gửi, biểu mẫu WhatsApp Flow, tên và địa chỉ của vị trí cũng tới được bot.
- **Bot nhận ra khách đến từ quảng cáo nào** (quảng cáo bấm để nhắn WhatsApp) và khách đang hỏi sản phẩm nào trong catalog, nhờ đó trả lời đúng ý.
- **Khi bot tạm dừng hoặc bạn đang tiếp quản, khách hết thấy "đang soạn tin..." rồi im bặt.** Dòng này chỉ hiện lúc bot thật sự trả lời.
- **Khi WhatsApp giới hạn tần suất, bot đợi rồi gửi lại**. Video gửi đi xem được luôn trong chat, ảnh quá cỡ tự chuyển thành tài liệu để gửi thay vì báo lỗi.

## [1.54.0] - 2026-11-21
### Thêm mới
- **Rời nhóm Zalo ngay ở menu "..." của trang Hội thoại.** Lịch sử chat vẫn giữ trong Naota, ở bộ lọc Đã ẩn.
- **Nút Chặn có ở mọi kênh.** Messenger và Zalo chặn thật trên nền tảng; kênh khác chặn trong Naota: bot im, chat ẩn đi, tin mới không làm nó hiện lại.
- **Có thêm Bỏ chặn** cho cuộc chat đã bị chặn, đưa về đúng chế độ trả lời lúc trước.
### Sửa lỗi
- **Hội thoại của bot Telegram (và mọi kênh bot khác) hiện lại trong lịch sử của cộng sự nối với bot.** Bot nào được lưu brain theo một cách viết khác của cùng brain đó (đường dẫn đầy đủ từ bản cũ, có dấu `/` ở cuối, hay thư mục brain đã dời chỗ) vẫn trả lời bình thường, nhưng cuộc chat của nó không bao giờ lên cột Lịch sử của cộng sự. Giờ Naota so theo brain mà hội thoại thực sự được lưu, và tên cộng sự có dấu tiếng Việt cũng khớp dù file tạo trên macOS.
- **Chấm đỏ ở thư mục hội thoại chỉ sáng khi chat đã xong mà bạn chưa đọc.** Chat còn đang chạy thì hiện vòng xoay, không bật chấm đỏ ở thư mục, ở dòng "Chưa xếp nhóm", ở chính dòng chat hay ở menu bên trái. Chat đang mở trên màn hình cũng không tính. Chỉ khi lượt chạy xong mà chưa được xem thì chấm đỏ mới hiện.
- **Mở lại hội thoại không còn âm thầm hiện bản cũ.** Nếu máy chủ trả lời chậm hoặc lỗi, khung chat nói rõ đang hiện bản lưu trên máy và có nút Thử lại, không để tin cũ nằm đó như thể là mới nhất.
- **Hội thoại tải mãi không mở được nay có lời báo.** Sau vài giây chờ, Naota nói cuộc trò chuyện đang tải lâu và cho bấm Thử lại.
- **Một tin hiển thị bị lỗi không kéo theo mất các tin phía sau.** Tin lỗi hiện thành chữ thường, những tin khác vẫn đủ, còn lỗi được ghi lại trên trang Sức khoẻ để dễ dò nguyên nhân.
- **Hồ sơ tự học thôi ghi "chủ cửa hàng".** Nay hồ sơ gọi người đang chat là "đối tượng" và lấy người đó làm chủ thể, chẳng hạn "đối tượng được gọi là anh Việt, đối tượng xưng anh", dùng được cả khi bot không phục vụ kinh doanh. Hồ sơ cũ sẽ đổi theo ở lần cập nhật tới.
- **Nối nick Zalo thứ hai thôi làm nick thứ nhất rớt kết nối.** Ngày 19 và 20/11/2026 có hai người báo: mỗi nick một bot ở hai brain, vừa quét QR cho nick thứ hai là thẻ bot của nick thứ nhất báo "Một phiên khác của cùng nick đang giành kết nối Zalo", bot lỡ phần lớn tin, dù không ai mở Zalo Web.
- **Quét QR bằng nick đã kết nối thì Naota báo ngay, không tạo kết nối thứ hai.** Câu báo nêu tên kết nối đang giữ nick đó. Muốn nối nick khác, mở app Zalo bằng nick đó rồi quét lại.
- **Bot Zalo cá nhân đọc được tin là thẻ link.** Trước kia, link người khác gửi (Zalo hiện thành thẻ có tiêu đề và ảnh) bị xếp vào nhóm "khác" nên bot làm ngơ, kể cả khi người gửi có tag bot. Nay thẻ link được đọc giống tin chữ, có tiêu đề, mô tả và địa chỉ link.
- **Hộp thư và lịch sử giữ lại địa chỉ link.** Tin thẻ link không còn chỉ hiện dòng mô tả của trang mà có cả link để bấm, kể cả tin nhập lại từ lịch sử.
### Cải thiện
- **Mục "Chưa xếp nhóm" cũng hiện chấm đỏ.** Khi có cuộc chat chưa nằm trong dự án nào mà còn câu trả lời chưa đọc, mục Chưa xếp nhóm trong ô chọn dự án sẽ có chấm đỏ như các dự án. Đọc xong hoặc đưa cuộc chat đó vào một dự án là chấm tự tắt.
- **Hội thoại đang mở cũng đánh dấu chưa đọc được.** Nút này nay có cả trong menu "..." của hội thoại đang xem. Bấm xong, chấm đỏ hiện liền và giữ nguyên cho tới khi bạn sang hội thoại khác rồi quay về, tiện đánh dấu việc còn dở để xem lại sau.

## [1.53.0] - 2026-11-20
### Thêm mới
- **Nhờ Naota đặt lịch chạy script ngay trong chat.** Ví dụ "mỗi phút chạy check_shop.py": job chạy thẳng script, không gọi model nên rẻ, và chạy được mỗi phút.
- **Việc "Chờ bạn" của nhóm nay trả lời được, không chỉ có Thử lại.** Bấm **Trả lời** nằm cạnh Thử lại, rồi chọn "Làm tiếp" để thành viên làm lại bước đó cùng câu trả lời của bạn, hoặc chọn "Hỏi lại" để hỏi cho rõ trước, lúc đó việc vẫn đợi bạn.
- Cả câu trả lời lẫn câu hỏi đều hiện trong khung chat của nhóm, phía trên có trích lý do việc bị dừng, nên đọc lại vẫn hiểu đang trả lời về chuyện gì.
- **Tab Thông tin của team gọn gàng giống Zalo.** Mỗi mục Ảnh, File, Link chỉ hiện vài thứ mới nhất, có nút **Xem tất cả**.
- **Kho lưu trữ:** bấm Xem tất cả thì mở luôn ở bảng bên, gồm ba tab Ảnh, File, Link, ô tìm gõ không dấu vẫn được, sắp theo ngày và chia trang, mỗi trang 20 mục.
- File nào cũng có ô màu ghi đuôi file và dung lượng, báo **File không còn** nếu file đã bị xoá hay chuyển chỗ. Team trên 200 file nay xem được toàn bộ.
### Sửa lỗi
- **Danh sách model Codex nhận đủ bản mới hơn đã cài.** Naota so phiên bản Codex trên `PATH` với bản cài trong thư mục người dùng để không bỏ sót model mới.
- **Ở trang Nhiệm vụ, duyệt một mốc của quy trình là quy trình chạy tiếp, không hỏi duyệt lần nữa.** Trước kia mỗi lần trả lời, quy trình chạy lại từ bước đầu nên lại dừng ở đúng mốc cũ. Nay trả lời "Duyệt", "ok" hay "đồng ý" là chạy tiếp từ mốc đó. Nếu là câu yêu cầu sửa thì quy trình vẫn làm lại kèm lời sửa như trước.
- **Việc chạy quy trình ở trang Nhiệm vụ biết chờ gói mở lại.** Trước kia gặp bước bị gói thuê bao hết lượt, việc thử lại liền, xài hết 3 lần thử trong vài giây rồi kẹt. Nay việc tự hẹn chạy lại vào đúng giờ gói mở, và lần đó không tính vào số lần thử.
- **Naota không còn bị kẹt cảnh mất kết nối vì một bản chạy thừa giữ cổng.** Trên Mac, bản launchd quản lý giờ tự tắt bản Naota chạy lạc rồi tiếp quản; bản thừa khác thì thoát ngay, không chạy phần khởi động.
- **Trên Mac, cập nhật luôn đổi ca bằng launchd**, dù lệnh kiểm tra của launchd có lỗi, nên hết sinh ra bản chạy nằm ngoài launchd.
- **Naota Store không còn trống trơn khi máy chưa đặt mật khẩu.** Cài gói cần đăng nhập thật, nên trước đây Store bị chặn mà không nói vì sao. Giờ trang nói rõ cần đặt mật khẩu và có nút Đặt mật khẩu dẫn thẳng tới trang Tài khoản.
### Cải thiện
- **Kết quả của lịch được lưu trọn, không bị cắt ở 2.000 ký tự nữa.** Lần chạy sau vẫn chỉ đọc phần đầu cho gọn, nhưng nay biết rõ phần đó đã bị cắt.
- **Lịch lặp bị lỡ lượt sẽ được ghi "lỡ N lần" trên trang Nhiệm vụ.** Trước kia khi một lượt chạy trễ hoặc chạy lâu, các lượt sau bị bỏ mà chẳng ai hay.

## [1.52.0] - 2026-11-20
### Thêm mới
- **Đăng video lên Trang kèm ảnh bìa.** Công cụ đăng video nay nhận thêm ảnh .jpg/.png làm thumbnail mặc định, có cả chế độ đăng kiểu Reels. Kết quả nói rõ ảnh bìa đã được gắn hay chưa.
- **Naota nhắn khách được ngay từ khung chat.** Bảo Naota "trả lời chị Lan là còn size M", nó tìm cuộc chat trên trang Hội thoại rồi gửi đúng Page Messenger, Instagram, bot Telegram hay Zalo của cuộc đó, như bạn gõ ở Hộp thư. Trước đây Naota báo thiếu công cụ gửi Messenger và bắt bạn tự dán tin.
- **Tin gửi đi ghi là của bạn, bot của cuộc đó vẫn chạy như cũ.** Chỉ bạn ra lệnh được việc này: khách nhắn bot không đọc hay nhắn được cho khách khác, và Naota chỉ thấy cuộc chat của brain đang dùng.
- **Link Naota gửi trên WhatsApp hiện thẻ xem trước** với tiêu đề và ảnh của trang, không còn là link trần.
- **Bot học theo câu bạn đã xác nhận.** Bản nháp trong Hộp thư có ô tick "Bot học câu này", bật sẵn. Khi bạn gửi câu có kèm lệnh của mình, hoặc câu bạn tự sửa, câu đó được lưu vào tài liệu của Agent (file `tri-thuc-chatbot/<tên-agent>.md`). Lần sau khách khác hỏi chuyện giống vậy, bot trả lời đúng theo câu bạn đã xác nhận. Nếu là chuyện riêng của một khách thì bỏ tick.
### Sửa lỗi
- **Thẻ bot hiện tên Fanpage thay vì Page ID dạng số.** Trang gắn bằng cách dán token trước đây chỉ lưu ID nên chip kênh hiện một dãy số, khó biết là Trang nào. Nay mỗi lần bot khởi động, Naota lưu tên thật của Trang và chip hiện tên đó. Nhãn bạn tự đặt (tên viết tắt) vẫn được ưu tiên, còn ID xem được khi rê chuột vào chip.
- **Nút soạn trả lời khách làm theo đúng lệnh của chủ.** Ví dụ gõ "lịch đã xác nhận 20h ngày 21 và 22" rồi bấm soạn, câu trả lời sẽ báo đúng lịch đó. Hết cảnh viết "em chưa có lịch xác nhận" chỉ vì tài liệu chưa ghi hoặc bot từng nói "đang kiểm tra". Lệnh của chủ được coi là lời mới nhất, xếp trên tài liệu và lịch sử cuộc chat, không cần kèm danh sách câu cấm nào. Bấm Viết lại cũng làm theo lệnh đó.
### Cải thiện
- **"A.I. soạn" đổi tên thành "Naota soạn"** ở nút trong ô nhập, chế độ trên đầu cuộc chat và các dòng của bản nháp.

## [1.51.0] - 2026-11-20
### Thêm mới
- **Khung chat hiện được công thức toán.** Công thức viết theo dạng `$...$`, `$$...$$`, `\(...\)` hoặc `\[...\]` nay hiện thành phân số, căn, mũ giống trong sách, không còn để nguyên mã. Thư viện KaTeX chỉ tải ở lần đầu gặp công thức, mất mạng thì vẫn thấy mã gốc. Số tiền như "$5 và $10" không bị hiểu nhầm.
- **Link mở thẳng một việc.** Địa chỉ dạng `#task=<mã>` mở trang Nhiệm vụ rồi mở đúng việc đó: việc của bạn (`m:`), nhắc hẹn (`r:`) hoặc việc Naota làm (`k:`). Trang ngoài như bảng điều hành tự làm có thể dẫn thẳng tới một việc thay vì chỉ tới trang Nhiệm vụ.
### Sửa lỗi
- **Gọi `naota_team` không còn báo "không tồn tại" khi hub bật chế độ lazy.** Khi có nhiều công cụ, hub giấu bớt sau ô tìm kiếm, nhưng trợ lý quen gọi thẳng tên nên bị báo lỗi. Giờ gọi thẳng tên vẫn chạy đúng công cụ, vẫn qua cùng lớp quyền. Lối tắt huỷ lịch nhắc cũng chạy lại được khi lazy bật.
- **/goal và /plan gõ ở cuối hay giữa câu giờ chạy được.** Trước đây chỉ ăn khi đứng đầu tin, gõ "...làm luôn giúp anh /goal" thì Naota chỉ chat thường. Phần chữ còn lại thành nội dung của mục tiêu.
- **Skill, agent, workflow vừa cài giữa cuộc trò chuyện dùng được liền bằng "/" ngay giữa câu.** Gặp tên lạ, trang tải lại danh sách trước khi gửi, không coi đó là chữ thường nữa.
- **Gọi agent hay workflow không cần gõ tiền tố.** "/seo-pro" mở luôn agent seo-pro, giống "/agent-seo-pro".
- **Có dấu câu liền sau lệnh thì lệnh vẫn ăn.** Gõ "/viet-email," hay "/goal." vẫn được nhận.
- **Ảnh phóng to trong chat hết bị dạt sang trái.** Bấm vào ảnh để xem cỡ thật: ảnh nhỏ hơn màn hình nay nằm chính giữa, ảnh to hơn thì mở ngay chỗ vừa bấm.
### Cải thiện
- **Chuông thông báo gọn hẳn.** Câu trả lời của trò chuyện, trợ lý và team không còn đẩy lên chuông. Thay vào đó là **chấm đỏ** ở mục Trò chuyện, Trợ lý, Team trên menu, như chấm đỏ đang có ở từng cuộc chat.
- **Việc chạy theo lịch thôi kêu chuông mỗi lượt.** Kết quả vẫn gửi về đúng khung chat hoặc Telegram. Chuông chỉ kêu khi việc lỗi hẳn, hoặc khi chính lượt chạy thấy chuyện anh cần tự tay xử lý.
- **Tiêu đề thông báo đọc dễ hơn.** Mỗi lượt chạy tự đặt một dòng tiêu đề ngắn nói kết quả, bỏ kiểu "Em kiểm tra..." và không nhắc lại tiêu đề ở dòng dưới.
- **Hội thoại chưa đọc được đưa lên đầu danh sách.** Những cuộc có chấm đỏ nay gom vào nhóm **Chưa đọc** nằm ngay dưới nhóm Đã ghim, kể cả cuộc cũ ở tận trang sau. Đọc xong, cuộc đó trở về đúng vị trí theo ngày.
- **Gõ thêm lúc Naota đang làm, nút Dừng tự đổi thành nút Gửi** ngay tại chỗ, đỡ tốn chỗ. Xoá hết chữ trong ô thì nút Dừng quay lại.
- **Tab Đã học và Tài liệu chia thành trang, 20 mục mỗi trang.** Danh sách dài có ô tìm (gõ không dấu vẫn tìm ra) và nút Thêm nằm ngay phía trên, không phải cuộn hết danh sách.
- **Ghi chú Đã học nhìn dễ hơn.** Lọc nhanh theo Sự thật, Quyết định, Thuật ngữ, mỗi loại có màu riêng, ghi chú do bạn viết có vạch cam ở bên trái.
- **Một khung rộng để sửa ghi chú, bài học và mô tả tài liệu.** Không còn ô nhập một dòng của trình duyệt nữa: chữ hiện đủ, có số ký tự, chọn lại được loại ghi chú, bấm Ctrl+Enter là lưu. Trên điện thoại, khung trượt từ dưới lên.
- **Naota tìm đúng tool hơn hẳn khi có nhiều nguồn.** Câu hỏi đời thường như "doanh thu hôm nay trên POS", "lịch sử tin nhắn Zalo", "chi phí Google Ads" giờ ra đúng tool, kể cả khi mô tả tool viết tiếng Anh. Trên bộ 55 câu thử thật, tỉ lệ tìm trúng từ 20 lên 55.
- **Gọi tên một nguồn là thấy các tool của nguồn ấy**. Các tài khoản cùng loại (ba shop POS, hai Zalo) gom vào một dòng, nên tool khác không bị lấn chỗ.
- **Gọi tool thiếu tiền tố hay gõ sai tên vẫn chạy** nếu chỉ có một tool khớp, nhiều tool khớp thì Naota nêu tên để chọn. Kết quả tìm cũng ngắn hơn để vẫn tiết kiệm token.

## [1.50.0] - 2026-11-19
### Thêm mới
- **File nhân viên gửi khách trên Zalo OA và Fanpage, bot cũng đọc được.** Khi nhân viên gửi báo giá PDF, Word, Excel hay ảnh từ app OA hoặc hộp thư Trang, file đó hiện trong Hộp thư với nhãn Nhân viên. Bot nắm nội dung để trả lời lúc khách hỏi lại. Ảnh thì nhờ một bộ não đã kết nối và có mắt đọc giúp.
- **Khách gửi file PDF, Word, Excel thì bot đọc được nội dung**, chứ không chỉ biết "có file" như trước.
- **Mỗi trợ lý trên trang Cộng sự có thêm tab Đã học.** Nút ở thanh trên cùng giờ mang tên "Tài liệu & Đã học". Tab này cho thấy các bài học trợ lý tự rút ra trong lúc làm, đúng những bài đang được dùng, và chỗ áp dụng (chat riêng, trong nhóm, mọi nơi). Bạn có thể sửa, xoá, thêm bài học ngay tại đây, như tab Đã học của project.
- Bài học do bạn thêm áp dụng ở mọi nơi. Bài bạn đã sửa thuộc về bạn, danh sách có đầy cũng không bị thay. Bài bị xoá thì trợ lý ngừng dùng, và không tự học lại câu y hệt.
- **Naota Store có tab Tất cả.** Tab đứng đầu hàng, gom mọi trợ lý, kỹ năng, quy trình, công cụ và kết nối vào một lưới, và kho mở ra ở tab này. Ô tìm ở đây tìm trên cả kho, mỗi thẻ ghi rõ nó thuộc loại nào.
- **Một tab tìm không ra thì hiện nút tìm trong Tất cả.** Trên nút có sẵn số mục khớp ở những tab khác, chữ bạn gõ vẫn được giữ.
### Sửa lỗi
- **Mỗi lần cộng sự tự làm đều được ghi vào tab Công việc.** Trước kia phần Auto báo "Hôm nay đã tự làm 1 lần" nhưng tab Công việc lại trống. Lý do là tab chỉ đọc mục tiêu, việc team, việc chat và quy trình. Nay mỗi lần cộng sự tự nhìn quanh hoặc tự xem lại thành một thẻ ở nguồn Auto, có ghi kết quả: tự làm gì, có nhắn bạn, đề xuất việc gì, hay chẳng thấy việc gì cần làm. Hai bên đọc chung một sổ nên số lần hôm nay luôn bằng số thẻ.
- **Trên trang Chatbot, biểu tượng chờ nay quay thật.** Trước kia nút "A.I. đang viết...", nút Gửi bản nháp, mic khi đang chép lời và thẻ hồ sơ khách đều không nhúc nhích.
- **Playwright không còn báo "chưa cài trình duyệt" sau khi Naota vừa tải xong.** Naota giờ chỉ thẳng cho Playwright file trình duyệt nó đã tải, nên hai bên lệch phiên bản cũng chạy được. Ai đã tự chọn trình duyệt riêng thì Naota giữ nguyên.
- **Hết cảnh bảng chọn repository bị cắt, trong dự án lẫn trong team.** Trước kia mục "Đã chọn" chỉ là một dải mỏng, còn danh sách phía dưới không cuộn xuống được các repository cuối. Nay mỗi dòng hiện đủ, danh sách cuộn như thường, ở tài liệu dự án, tài liệu cộng sự, ô tạo team và khung chat team.
- **Cài một gói trong Kho cho nhiều brain được rồi.** Trước kia gói đã cài ở một brain thì qua brain khác chỉ thấy "đã cài" với nút Tắt và Gỡ, không có cách đưa trợ lý và skill của gói sang. Nay thẻ gói có nút "Cài vào brain này". Khi cập nhật gói, mọi brain đã cài đều lên bản mới, chỗ bạn tự sửa vẫn được giữ. Khi gỡ gói, gói rời khỏi mọi brain, hộp xác nhận ghi tên từng brain.
- **Ô chọn nhóm trong Chatbot hết hiện id trần.** Trước kia nhóm đã tick nhưng bị ô tìm lọc mất, hay cũ hơn 80 cuộc chat gần nhất, sẽ hiện thành một dãy số dài. Nay nhóm nào cũng có tên thật lấy từ Hộp thư. Nhóm chưa biết tên thì hiện "Nhóm …" cùng phần đuôi id.
### Cải thiện
- **Cần bật thêm một lần:** Zalo OA bật sự kiện `oa_send_text`, `oa_send_image`, `oa_send_file` ở mục Webhook của app. Fanpage bấm **Sửa tự động** ở bảng kiểm tra để Naota bật `message_echoes`.
- Ở ngăn tài liệu trang Cộng sự, tab được đặt phía trên công tắc "Của trợ lý / Chỉ cuộc này", bởi công tắc này chỉ thuộc tab Tài liệu.
- **Dùng lại key Google cho mọi dịch vụ Google.** Hàng "Dùng lại key này" giờ nằm ngay đầu form, có cả ở Google Ads, Analytics, Merchant Center, Search Console, và mượn được key (kể cả service account) đã lưu ở bất kỳ dịch vụ Google nào. Google chỉ cho xem Client Secret đúng một lần lúc tạo, nên key trong Naota thường là bản duy nhất còn lại.
- **Đổi key ngay tại kết nối.** Với Gmail, Lịch, Analytics, Ads..., mục "Kết nối lại (đăng nhập / đổi key)" nay mở ra form đổi key. Bạn chọn key đã lưu ở dịch vụ khác hoặc dán key mới, sau đó đăng nhập lại.
- **Cảnh báo trước khi mất key.** Khi bạn xoá kết nối cuối cùng đang giữ một key Google, hộp xác nhận báo rõ điều đó và chỉ cách giữ key lại.
- **Bấm "A.I. viết" hoặc "Viết lại" ở Hộp thư là thấy ngay A.I. đang làm tới đâu.** Ngay chỗ bản nháp sắp hiện có khung "A.I. đang viết", gồm biểu tượng nhấp nháy, dòng chữ báo bước đang làm (đọc cuộc chat, tra tài liệu, xem ảnh khách gửi, viết câu trả lời), số giây đã chờ và ba vạch chạy. Sau 25 giây, khung nhẹ nhàng báo A.I. vẫn đang viết, để không ai nghĩ là lỗi.
- **Bản nháp ra nhanh hơn chút:** việc tra tài liệu, lấy ngữ cảnh plugin và xem ảnh khách gửi nay làm song song, không làm từng việc một nữa.

## [1.49.0] - 2026-11-19
### Sửa lỗi
- **Trang Mức dùng ước tính số tiết kiệm khớp với phần thật sự gửi đi.** Trước kia mức Tối ưu chỉ đếm bản luật rút gọn mà bỏ sót phần nền vẫn gửi theo (trong đó có khối luật kênh chat), vì vậy trang báo giảm 84% với mọi bộ não. Nay bộ não chạy API key thấy số thật. Gói thuê bao (Claude Code, ChatGPT...) thì thấy rõ bộ luật vẫn giữ nguyên, chỉ bộ nhớ và skill là nạp phần liên quan.
- **Phần token tiết kiệm cộng dồn hết tính mọi lượt mức Siêu tiết kiệm như thể đều đi đường tắt.** Đường tắt chỉ dành cho câu hỏi đơn giản, vì thế phần cộng dồn tính theo giá mức Tối ưu. Phần "đo được" trên trang vẫn cho biết đường tắt bớt thật được bao nhiêu.
### Cải thiện
- **Trên bộ não dùng khóa API, việc chạy nền gửi bớt khoảng 60% token.** Ở mỗi lần gọi công cụ, việc Kanban, việc lặp và nhắc hẹn có làm việc chỉ mang bộ luật việc nền ngắn, không mang cả bộ luật chat. Luật hành động vẫn đủ: làm đúng việc trong mức quyền, không bịa số, báo kết quả cho đúng người giao, không hứa suông, không tự đẻ thêm việc, plugin mới luôn tắt. Đã chạy thử bằng model thật với 7 loại việc nền mẫu, kết quả bằng bản đầy đủ.
- **Gói thuê bao giữ như cũ.** Claude Code, ChatGPT, Grok, Antigravity vẫn nhận bộ luật đầy đủ. Đang bật thử cho chừng 10% việc chạy nền, chọn mức Tắt thì tắt.
- **Skill dài nạp có chọn lọc, Naota chọn trước khi nạp.** Với skill kiểu thực đơn như trình tạo agent/loop/plugin, Naota chỉ nạp phần yêu cầu cần cùng mọi mục luật (và phần nó dặn tạo trước, như workflow kéo theo mẫu agent), nhẹ hơn khoảng 47-63%. Đo bằng model thật trên 7 loại yêu cầu, câu trả lời đủ ý như khi nạp cả skill.
- **Mọi ngôn ngữ như nhau.** Cách chọn không dựa vào tiếng Việt hay tiếng Anh: tách chữ được mọi hệ chữ (kể cả Trung, Nhật, Hàn, Thái), nhận cả từ có đuôi biến đổi (tiếng Nga, Đức, Thổ, Hàn), và tự tìm từ thừa ngay trong skill. Người hỏi bằng ngôn ngữ khác skill thì model tóm việc bằng ngôn ngữ của skill để Naota chọn đúng phần. Không chắc là nạp cả skill như cũ, và skill dạng quy trình liền mạch luôn nạp đủ.
- **Học từ cách dùng.** Phần nào model hay phải lấy thêm thì lần sau Naota nạp sẵn. Bật thử cho khoảng 10% phiên chat trước, tắt theo mức Tắt.
- **Lượt dài tốn ít token hơn, với mọi bộ não.** Model gọi lại đúng công cụ với đúng tham số mà kết quả y hệt lần trước thì nhận một dòng tham chiếu thay vì cả khối chữ lần nữa. Công cụ vẫn chạy lại thật, nên dữ liệu đổi là model nhận bản mới đầy đủ. Với Claude Code và Codex, việc này làm ở cổng hub, và Naota quên sổ của lượt đó mỗi khi chúng nén hội thoại.
- **JSON gọn lại.** Kết quả JSON có thụt lề hoặc chữ Việt bị mã hoá sẽ được viết lại gọn hơn, nội dung không đổi. Riêng tệp, terminal, trang web và skill vẫn giữ đúng từng ký tự.
- Trên trang Mức dùng, chọn mức **Tắt** là cả hai cách tiết kiệm này cùng tắt. Số ký tự bớt được hiện chung trong dòng kết quả tool ở trang đó.

## [1.48.0] - 2026-11-19
### Thêm mới
- **Khung chat nhóm có nút @.** Trợ lý tag bạn nhưng tin đã trôi khỏi màn hình thì ở góc dưới bên phải sẽ có nút tròn mang chữ @ và số tin đang chờ. Bấm một lần là cuộn tới đúng tin ấy, bấm nữa là sang tin sau. Đọc hết hoặc bạn đã trả lời thì nút tự ẩn đi.
- **Ở tab Team thấy được model của mỗi thành viên.** Dưới tên từng trợ lý có một dòng ghi engine và model đang chạy, trợ lý chưa chọn model riêng thì ghi rõ "Model chính", giúp dễ kiểm soát cả nhóm.
- **Trả lời được thẻ Xin duyệt trong chat team.** Thẻ còn hai nút lớn có icon: Duyệt và Trả lời. Trả lời mở một khung ngay trong thẻ với ba lựa chọn: Hỏi thêm (câu hỏi vào chat kèm trích dẫn, gọi đúng cộng sự đã xin, thẻ vẫn chờ bạn), Sửa (gửi yêu cầu sửa như trước) và Từ chối. Mỗi lựa chọn có vài câu gợi ý bấm nhanh. Bấm icon trích ở một dòng (Sẽ làm, Ảnh hưởng) để hỏi đúng dòng đó. Ctrl hoặc Cmd + Enter để gửi, Esc để đóng. Không còn hộp hỏi xám của trình duyệt.
### Sửa lỗi
- **Mở team không còn đứng lâu ở "Đang tải tin nhắn của nhóm".** Trước kia cứ mở là máy chủ lại cộng chi phí model của cả team từ đầu tới giờ, team càng cũ càng chậm, dù màn hình đã không hiện con số này. Nay bước đó bị bỏ hẳn lúc mở team.
- **Tab Thông tin của team hết treo ở "Đang tải...".** Mở team ở tab Việc rồi chuyển sang Thông tin, ảnh, tài liệu và link của team hiện ra ngay.
- **Gõ / trong Team, danh sách skill không còn chữ đè lên nhau.** Mỗi skill có một dòng tên và một dòng mô tả, tên dài thì cắt bằng dấu ba chấm, danh sách dài thì cuộn được.
- **Trên điện thoại, thanh "Đang xem tin của việc" chỉ còn một dòng**: tên việc, một icon để mở nghiệm thu và mức dùng, một dấu X để quay lại xem mọi tin. Trước kia thanh này chiếm ba dòng và đẩy khung chat xuống dưới.
- **Trong khung chi tiết của viên thuốc, bấm tên việc hoặc "Mở tab Việc" nay mở đúng chỗ cần mở,** chứ trước kia khung chỉ đóng lại.
- **Khi bạn đang xem tin của một việc khác, việc bạn đã trả lời không hiện lại trên viên thuốc.** Việc chưa có tin nào thì khung chat báo đúng là chưa có tin.
- **Dòng "đang gõ" hiện phía trên ô nhập thì câu gợi ý trả lời không còn đè lên nó**, ở cả trang Team và chat chính.
### Cải thiện
- **Tab cài đặt của team gọn hẳn và tự lưu.** Bỏ mục Nâng cao (nghiệm thu, mức dùng, các con số giới hạn, quyền chi tiết của phó nhóm, bảng giới hạn, sổ lần trả lời): Naota tự lo theo mặc định, còn quyền của phó nhóm theo ba mức đã chọn. Tên và mô tả tự lưu khi rời ô, tạm dừng là một công tắc, không còn nút Lưu. Lưu trữ và Xoá team đứng riêng ở cuối, viền đỏ. Hai lựa chọn "Hành động ra ngoài của nhóm" là thẻ chọn giống ba mức tự quyết.
- **Tin báo hết lượt đã bỏ nút "Mở giới hạn của team"**, vì giờ chẳng còn con số nào để mở; nút Thử lại vẫn giữ.
- **Team không còn giới hạn số lần trả lời mỗi ngày.** Trước đây một team dùng hết 100 lần trả lời trong ngày thì mọi cộng sự dừng với "Team đã hết số lần trả lời cho phép", và "Mở giới hạn của team" chỉ nâng thêm từng nấc. Nay không còn trần theo ngày, kể cả với team đã lưu một con số trước đây, với nút "Cho thêm lượt" hay quyền tự quyết của phó nhóm. Giới hạn của từng việc giữ nguyên. Việc đang dừng vì hết lượt ngày thì bấm "Cho thêm lượt" hay "Thử lại" để chạy tiếp.
- **Nút nhảy tới tin được tag nay đặt ở góc trên.** Đó là nút tròn có mũi tên chỉ lên, bên dưới là @ và số tin đang chờ, giống Zalo, bởi tin được tag thường ở phía trên. Nút hiện hay ẩn đều không làm tin đang đọc bị xô lệch.
- **Team chỉ tải những tin mới nhất, cuộn lên thì mới tải thêm tin cũ.** Khi gần chạm đầu khung chat, app tự tải thêm một trang mà vẫn giữ chỗ bạn đang đọc, như khung chat chính và trang Chatbot. Trong lúc tải có dòng "Đang tải tin cũ...".
- **Các việc của team chạy cùng lúc.** Việc nào giao cho team cũng bắt đầu liền, cả việc giao chung cho cả team (trước kia việc chung phải đợi nhau vì đều tính là của phó nhóm).
- **Chỉ đợi khi cần kết quả của người khác:** những phần có thứ tự trước sau trong một việc vẫn đợi nhau, việc anh ghi kiểu "sau khi … xong", "lần lượt" vẫn đợi việc đứng trước. Mỗi cộng sự làm từng phần được giao theo đúng thứ tự giao.
- **Hết giới hạn số việc mỗi team (trước là 3) và số team chạy cùng lúc (trước là 4).** Bước nào đợi một cộng sự đang bận việc khác trong cùng team thì cứ đợi tới lượt, không bị báo dừng "bận quá lâu" nữa.
- **Tab Việc của team được làm lại giống trang Nhiệm vụ.** Mỗi việc là một thẻ, bên dưới là từng thành viên đang ở đâu: xong, đang làm hay chờ lượt, có kèm lời giao. Việc đang đợi bạn được xếp lên đầu.
- **Nút chữ chuyển sang icon.** Sửa yêu cầu, nghiệm thu, huỷ, ưu tiên và cất vào Lưu trữ nay đều là icon, chỉ việc đang chờ bạn mới còn một nút có chữ. Ba tab Thông tin, Việc, Team có icon riêng, tab Việc có thêm số việc đang mở.
- **Bấm vào việc đã hoàn thành là xem được tóm tắt:** xong lúc mấy giờ, ra kết quả gì, ai làm phần nào. Cả việc đã hoàn thành lẫn Lưu trữ đều chia trang, mỗi trang 5 việc.
- **Lưu trữ hết bị cắt ở mức 30 việc**, dài quá một trang thì có ô tìm. Nút "Xoá tất cả" nằm riêng ở cuối.
- **Bạn nhắn thêm trong team thì cộng sự đọc liền.** Nếu cộng sự đang soạn câu trả lời cho tin trước, nó dừng lại và trả lời chung cả hai tin, ưu tiên tin mới nhất. Không phải đợi trả lời xong câu trên rồi mới tới câu dưới nữa.
- **Đang làm một bước việc, phó nhóm vẫn đọc tin mới ở bước sau,** nhờ vậy đổi cách làm được ngay giữa chừng. Dòng trạng thái ghi rõ "Đã đọc giữa chừng".
- **Trả lời thẻ xin duyệt xong thì thông báo tự tắt.** Bấm Duyệt, Sửa, Từ chối hoặc Trả lời hỏi lại trên thẻ, thông báo đi kèm trong chuông sẽ thành đã đọc. Yêu cầu hết hạn hoặc bị huỷ cũng thế.
- **Trong cài đặt team, phó nhóm được làm nổi:** nằm ngay dưới chủ nhóm, có nền màu, viền nhấn và huy hiệu ngôi sao.
- **Việc của team thu gọn thành một viên thuốc ngay phía trên khung nhập,** như việc nền ở chat chính. Bấm vào thì mới mở chi tiết: vì sao dừng, nút xử lý, ai đang làm.
- **Bạn đã nhắn trong khung chat sau lúc việc dừng thì việc chờ bạn tự ẩn khỏi viên thuốc.** Việc đó vẫn nằm ở tab Việc tới khi xử lý xong.
- **Vai trong team có tên mới:** bạn, người lập team, là Trưởng nhóm; cộng sự dẫn dắt team là Phó nhóm (tên cũ là "Điều phối"). Nhãn vai luôn gói trong một dòng, còn "Chia việc", "Làm" ở mỗi bước thành tag nhỏ gọn.
- **Ngăn bên xếp tab Việc lên đầu** (Việc, Thông tin, Team). Team đang có việc thì mở là vào thẳng tab Việc, chưa có việc thì vào tab Thông tin.
- **Thẻ Xin duyệt gọn hơn.** Hạn duyệt hiện "còn 5 giờ" ở đầu thẻ cạnh nhãn "Chờ bạn"; bằng chứng và lời gọi thu vào một dòng có số, đường dẫn dài chỉ hiện tên tệp (rê chuột xem đủ). Thẻ nghiệm thu và cơ hội dùng chung khung nền đặc, bo 16px.

## [1.47.0] - 2026-11-19
### Thêm mới
- **Việc nền được giao kèm điều kiện hoàn thành cố định.** Việc mà script hay quy trình giao hằng ngày giữ đúng lời giao và được chấm theo đúng các điều kiện ấy, hết cảnh hôm đạt hôm kẹt.
- **Báo mỗi câu trả lời khi bạn không xem hội thoại đó.** Bật ô mới trong phần Thông báo đẩy của chuông: Naota trả lời xong là điện thoại kêu, nếu bạn đã chuyển sang app khác hoặc đang mở một hội thoại khác. Đang xem đúng hội thoại đó thì im. Bấm thông báo là mở thẳng hội thoại.
### Sửa lỗi
- **Khoá màn hình rồi mở lại vẫn thấy câu trả lời.** Hỏi trên điện thoại, khoá máy, lúc mở lại Naota tự kéo câu trả lời đã xong trong lúc vắng mặt, không phải hỏi lại hay treo màn hình chờ.
- **Tắt hẳn app trên màn hình chính rồi mở lại vẫn thấy đủ câu trả lời.** Trước kia khung chat chỉ hiện bản cũ lưu trên máy, phải vào Lịch sử bấm lại mới ra.
- **Việc nền trả lời `[SILENT]` thì kết thúc im lặng**, giống nhắc hẹn: mỗi lần chạy không còn tin "không có gì", máy tự kiểm cũng không chấm trượt.
- **Sửa lịch đổi được mức quyền, nơi nhận kết quả và giọng đọc.** Trước đây Naota báo "Đã sửa" mà lịch vẫn giữ mức cũ.
- **Wikilink tên ngắn kiểu `[[log]]` vẫn mở được** dù brain có nhiều file nhắc đến chữ ấy. Team cần duyệt mà chạy ChatGPT trên Docker bị từ chối thì câu báo luôn chỉ cách bật sandbox.
- **Chữ Naota viết trước và sau mỗi lần gọi công cụ không còn dính liền nhau** (kiểu "cần đăng nhập.Xong mục 3"). Mỗi đoạn mới bắt đầu ở một dòng mới, với Claude Code, Codex, Grok Build và Antigravity.
- **Ghi chú Naota viết trong lúc đang làm cũng theo đúng thứ tiếng bạn dùng**, không còn trôi sang tiếng Anh giữa chừng khi đọc code hay log.
- **Ảnh chụp màn hình của Playwright hiện ngay trong khung chat.** Trước đây khi Naota chụp màn hình một trang bằng Playwright, ảnh bị đổi thành một chuỗi ký tự dài gửi cho model, nên bạn không thấy gì trong khung chat. Giờ ảnh được lưu vào bộ não ở `attachments/tool-images/` và Naota nhúng nó vào câu trả lời để bạn xem trước. Ảnh do công cụ khác trả về (biểu đồ, thiết kế) cũng được xử lý giống vậy.
### Cải thiện
- **Gõ thêm lúc đang theo đuổi mục tiêu không còn làm mục tiêu tạm dừng.** Tin bạn gửi được gộp vào mục tiêu: vòng đang chạy đọc nó ở bước kế tiếp, các vòng sau đều mang theo, nên bạn chỉnh hay mở rộng mục tiêu ngay khi Naota đang làm. Mỗi tin như vậy cho thêm một vòng (tối đa 10). Vòng nào báo đạt mà chưa kịp đọc tin của bạn thì Naota vẫn làm thêm một vòng cho tin đó. Nút Dừng vẫn tạm dừng mục tiêu như trước.
- Khi dự án khác có câu trả lời chưa đọc, thanh chọn dự án và danh sách dự án hiện chấm đỏ. Với dự án đang mở, dấu chỉ hiện trên từng cuộc chat để khỏi báo hai lần.
- Mở dự án thì dấu chưa đọc vẫn còn, tới lúc mở đúng cuộc chat mới hết. Có câu trả lời mới hoặc đã đọc ở tab khác thì dấu tự cập nhật.
- **Cập nhật xong là việc đang làm dở tự chạy lại.** Việc team bị ngắt giữa chừng tự làm tiếp từ đúng bước còn dở, câu team đang trả lời thì tự trả lời lại. Không phải bấm "Làm tiếp" hay "Thử lại" nữa.
- **Câu chat đang trả lời dở cũng tự được trả lời lại** lúc trang mở lại sau khi máy chủ khởi động, áp dụng cho chat chính và chat với cộng sự.
- **Việc nền trở về hàng đợi liền** chứ không đợi 90 giây, và lần bị ngắt không bị tính là một lần thử hỏng nữa.
- **Không làm trùng việc ra ngoài.** Bước nào đã kịp gửi tin, đăng bài hay tạo đơn trước khi máy chủ dừng thì Naota dừng lại báo bạn, không tự làm lại. Lượt workflow bị cắt không còn treo "đang chạy" mãi.
- **Số tin chưa đọc của cộng sự đặt ở góc dưới bên trái avatar.** Giờ chat có chỗ riêng ở góc dưới bên phải, trên điện thoại dòng thoáng hơn, còn trên máy tính dải avatar thu gọn cũng cho thấy ai có tin mới.
- **Lời nhắc "Thêm Naota vào Màn hình chính" không bung ngay lúc vừa đăng nhập nữa.** Trước đây nó hiện 12 giây sau khi mở trang, đè lên cả màn đăng nhập và bộ cài đặt lần đầu. Nay nó chỉ hiện khi bạn đã dùng Naota thật khoảng 3 phút (cộng dồn qua các lần mở), không lúc nào có màn đăng nhập, bộ cài đặt hay hộp khác đang mở, và không giữa lúc bạn đang gõ. Nút "Cài lên điện thoại" trong menu vẫn mở hướng dẫn bất cứ lúc nào.
- **Thông báo lượt chạy lâu không còn bị nuốt khi bạn đang ở hội thoại khác.** Trước đây cứ mở Naota là im, nay chỉ im khi màn hình đang hiện đúng hội thoại đó.

## [1.46.2] - 2026-11-17
### Sửa lỗi
- **Lệnh chạy nền hiện đúng dấu nháy.** Ở trang Văn phòng và dải việc nền, lệnh có dấu nháy đơn (như `<<'EOF'`) từng hiện thành một dãy dấu ngoặc khó đọc. Giờ lệnh hiện y như lúc gõ.

## [1.46.1] - 2026-11-17
### Sửa lỗi
- **Trang Chatbot mở lại được.** Bản 1.46.0 sót một dòng thừa trong mã trang Chatbot nên tab Bot trắng trơn, không tạo được bot. Đã bỏ dòng đó và thêm bài kiểm để lỗi này không lọt ra bản phát hành nữa.
### Cải thiện
- **Đổi tiếng Việt hay tiếng Anh ngay ở thanh bên trái.** Ô chọn ngôn ngữ giao diện trở lại chỗ cũ, trên dòng số phiên bản, khỏi phải vào Cài đặt. Ô trong Cài đặt vẫn còn, hai ô luôn khớp nhau.

## [1.46.0] - 2026-11-16
### Thêm mới
- **Kết nối API tuỳ chỉnh.** Dịch vụ có REST API và API key nhưng chưa có MCP (POS, CRM, vận chuyển, hoá đơn điện tử...) nay nối được tại trang Kết nối. Bạn dán địa chỉ gốc và key, thế là mọi bộ não gọi được API ấy.
- **Model không bao giờ cầm được key.** Key được mã hoá, server tự gắn key vào lời gọi và chỉ gửi đến đúng máy chủ đã khai. Lỡ key lọt vào kết quả thì cũng bị che.
- **Mặc định chỉ đọc.** Ở mức Chỉ đọc Naota chỉ gọi GET; muốn tạo, sửa, xoá trên dịch vụ đó thì nâng kết nối lên Toàn quyền.
- **Webhook tạo rồi vẫn sửa được.** Trong phần Cấu hình của từng webhook có nút Sửa, ngay trong cửa sổ đó đổi được tên, quy trình hoặc việc viết tay, ghi chú và mức quyền. Link và khoá không đổi, chỗ đang gửi sự kiện tới không cần sửa gì.
### Cải thiện
- **Thêm repo GitHub mới ngay ở project, trợ lý và hộp tạo team.** Danh sách chọn repo ở ba chỗ này nay có dòng "+ Thêm repository trên GitHub" như trong hội thoại. Cấp thêm repo trên GitHub xong quay lại là danh sách tự hiện repo mới, không cần tải lại trang.

## [1.45.0] - 2026-11-16
### Sửa lỗi
- **Chat với Naota qua Zalo không còn mặc định trả lời tiếng Việt.** Ai nhắn tiếng gì thì Naota trả lời tiếng đó.
- **Nhắc hẹn đặt qua Telegram báo theo đúng múi giờ trong Cài đặt của bạn**, không còn ghi "giờ Việt Nam" với tất cả mọi người.
- **Gemini 4 đã nhận mức nghĩ (Effort).** Trước kia chạy Gemini 4 Hydrogen, Argon hoặc Carbon bằng API key Gemini thì chọn mức nghĩ nào cũng vô ích, model luôn dùng mức mặc định của nó. Nay mức bạn chọn được gửi đi, và các đời Gemini về sau cũng tự nhận.
- **Tiền Gemini mới được trang Mức dùng tính đúng.** Trước kia Gemini 4 bị tính theo giá Gemini cũ nên trông rẻ hơn thật nhiều lần, còn Gemini 3.5 Flash-Lite lại bị tính giá bản Pro. Nay model nào cũng có giá riêng.
### Cải thiện
- **Luật lõi Naota gửi cho model nay viết bằng tiếng Anh, một bản cho mọi ngôn ngữ.** Gồm luật từng kênh chat, chế độ tiết kiệm token, vai Naota Core, đường dẫn agent và skill. Trước đây khoảng một phần tư lời dặn là tiếng Việt và nó kéo câu trả lời về tiếng Việt; nay Naota giữ đúng thứ tiếng bạn viết. Bạn vẫn chat tiếng Việt như cũ, Naota vẫn trả lời tiếng Việt.
- **Lời dặn về số token được rút ngắn**, nhờ vậy mỗi lượt chat nhẹ đi chút ít.

## [1.44.0] - 2026-11-15
### Sửa lỗi
- **Loop tự đặt nhiệm vụ giờ làm trọn nhiệm vụ trong một vòng, không còn dừng sau bước đầu.** Trước đây lời dặn "thực hiện 1 bước cụ thể" khiến loop nhiều bước (ví dụ đăng bài lên đủ các kênh) chỉ làm bước đầu rồi báo xong. Nay mỗi vòng làm đủ các bước nhiệm vụ ghi, bước nào lỗi thì ghi chú rồi làm tiếp bước sau.

## [1.43.0] - 2026-11-15
### Sửa lỗi
- **Naota không còn trả lời tiếng Việt khi bạn đang chat tiếng Anh.** Lời dặn ngôn ngữ viết lại bằng tiếng Anh, nói rõ ngôn ngữ bạn đã dặn thắng, và phần tiếng Việt xung quanh không phải gợi ý.
- **Việc chạy nền (Kanban, nhắc hẹn, loop) hết mặc định báo bằng tiếng Việt.** Ngôn ngữ báo theo đúng ngôn ngữ của đầu việc.
- **Câu trả lời bằng tiếng Nhật, Hàn, Trung, Thái được đọc bằng giọng người bản xứ**, còn tin tiếng Anh có kèm file không bị nhận nhầm là tiếng Việt nữa.
### Cải thiện
- **Naota trả lời bằng đúng thứ tiếng bạn viết, với mọi ngôn ngữ, giống Claude hay ChatGPT.** Ô ngôn ngữ ở Cài đặt nay chỉ đổi giao diện, chatbot cũng luôn trả lời khách bằng tiếng của khách. Muốn luôn nhận một thứ tiếng thì dặn Naota một lần; ai đã ghim ngôn ngữ trả lời từ trước được chuyển thành một câu trong hồ sơ, không mất.

## [1.42.0] - 2026-11-15
### Thêm mới
- **ChatGPT và Claude đổi được model và effort ngay trong câu lệnh gửi qua Naota Gate.** Bảo ChatGPT "bảo Naota làm việc này bằng Opus, effort cao" là xong: model được ghim cho hội thoại đó như khi bạn chọn trên thanh model (chip hiện đúng, đổi lại lúc nào cũng được), còn effort chỉ áp cho đúng tin đó, không đổi cài đặt chung. Công cụ mới `naota_chat_models` cho AI bên ngoài xem Naota có những model nào.
- **Việc ChatGPT giao xong mà nó đã thôi chờ thì chuông Naota báo về điện thoại**, kèm câu trả lời và câu cần nhắn sang ChatGPT ("xem kết quả Naota"). ChatGPT và Claude chưa cho máy ngoài đánh thức một cuộc chat, nên đây là đường ngắn nhất: nhắn một câu, công cụ mới `naota_chat_updates` trả mọi kết quả chưa đọc, kể cả ở một cuộc chat mới bên ChatGPT.
- **Project gắn được repository GitHub.** Bạn mở khung project, vào tab Tài liệu, bấm Thêm tài liệu và chọn Repository GitHub. Từ tin đầu tiên, mọi cuộc chat trong project đều có sẵn repository đó, mỗi cuộc chạy trên một nhánh riêng.
- **Gắn repository vào tài liệu của Cộng sự.** Mỗi cuộc chat riêng với trợ lý đó cũng tự có repository, Naota vẫn tự commit, đẩy lên GitHub và mở PR như thường.
- **Lúc tạo Nhóm đã chọn được repository.** Mục tài liệu trong hộp Tạo nhóm có nút Gắn repository GitHub, tạo nhóm xong là có sẵn repository.
### Sửa lỗi
- **Trên iPhone, chọn nhiều ảnh cùng lúc trong chat Nhóm nay đính kèm và gửi được.** Trước kia chọn vài ảnh xong thì ô nhập không hiện ảnh nào, chỉ lọt được một ảnh. Thêm tài liệu cho nhóm và nhập file nhóm cũng dùng cách chọn file đã sửa này.
### Cải thiện
- **ChatGPT chờ Naota lâu hơn trong cùng một lượt trả lời** (tới khoảng 10 phút) thay vì bỏ cuộc sau nửa phút, và biết Naota đã làm bao lâu.

## [1.41.0] - 2026-11-15
### Thêm mới
- **Bật Auto thì trợ lý tự nhìn quanh với toàn quyền.** Trong chat riêng, mỗi lần tự thức, trợ lý dùng hết công cụ đã kết nối (email, lịch, bán hàng, tra web...) và được tự làm việc thật theo vai của nó. Làm việc gì cũng luôn báo lại cho bạn.
- **Trợ lý tự đặt giờ kiểm lại.** Gặp việc có ngày giờ (giải chạy, cuộc hẹn, hạn nộp), nó tự đặt mốc, chẳng hạn sáng hay tối hôm trước. Đến giờ nó tự thức, xem lại nguồn rồi mới quyết định có nhắn hay không.
- **Là gợi ý và nhắc nhở, không phải thông báo.** Trợ lý chỉ nhắn khi chuyện đó mới, đúng lúc và làm được liền: nhiều nhất hai đoạn ngắn, một lời khuyên cụ thể, có link nguồn thật. Lời nhắc vào nhóm Nhắc lịch, còn gợi ý vào nhóm mới "Gợi ý của trợ lý" (mặc định vẫn đến bạn, muốn hạ hoặc tắt thì vào trang Thông báo).
- **Bảo cải tiến là trợ lý làm được, và hoàn tác được.** Khi bạn nói "cải tiến chính em" hoặc "sửa lại skill này", trợ lý tự sửa vai trò, hướng dẫn, skill, model của chính nó, trợ lý khác, skill, workflow, vòng lặp, bộ nhớ. Lần sửa nào cũng có mã và bản sao lưu, nói "hoàn tác #12" là trở về bản cũ.
- **Naota sửa được chính mã nguồn của nó.** Khi GitHub đã kết nối với repo mã nguồn Naota (`vuongtex/naota`), trợ lý tự gắn repo vào chat, sửa trên nhánh riêng; Naota tự kiểm, mở PR và merge khi CI xanh.
- **Tự cập nhật lên bản vừa phát hành.** Bảo "cập nhật đi", Naota chờ lượt chat xong rồi chạy đúng quy trình của nút Cập nhật, bản mới lỗi thì tự lùi.
### Sửa lỗi
- **File team vừa ghi, bấm vào là mở ra đọc.** Trước kia bấm link file trong chat nhóm thì chẳng có gì xảy ra. Nay file mở luôn trong khung chat nhóm, bấm X là về lại cuộc trò chuyện, chữ đang gõ dở vẫn giữ.
- **Ở trang chưa có chỗ cho trình sửa, file mở thành bảng nổi**, chẳng hạn link file ở trang Việc, nên bấm ở đâu cũng có phản hồi.
### Cải thiện
- **Bật Auto sẽ hỏi lại một lần**, ghi rõ đây là trao toàn quyền. Câu cũ "Auto không phải Toàn quyền" đã được thay bằng câu khớp với cách chạy mới.
- **Chỉ khi bạn ra lệnh mới được sửa.** Lượt tự thức của Auto và bot trò chuyện với khách chỉ được phép đề xuất. Những câu dặn cũ trong prompt bị mâu thuẫn đã được thay cho khớp.

## [1.40.0] - 2026-11-15
### Thêm mới
- **Link mở thẳng một trang của dashboard.** Link dạng `#p=tasks` (hay tên trang khác) mở đúng trang đó, kể cả khi tab Naota đang mở sẵn.
- **Huỷ việc nền ngay trong chat.** Bảo Naota huỷ một việc là việc rời hàng đợi, việc đang chạy dừng luôn, lý do được ghi vào nhật ký. Khi trả một việc chưa đạt về làm lại, có thể dặn thêm cách sửa và lần làm lại sẽ theo lời dặn đó.
- **Khi nối Fanpage có thêm ô "Đọc số liệu bài viết".** Đây là ô tuỳ chọn, xin quyền đọc lượt tiếp cận và lượt lưu của bài. Bảng kiểm tra Messenger cho biết Trang đã có quyền này hay chưa.
### Sửa lỗi
- **Việc chạy nền Naota tự bật khi chat bằng API key báo xong đúng lúc.** Trước đây việc kẹt ở trạng thái "đang chạy" tới khi khởi động lại máy chủ.
- **Chat đã ghim model thì giữ đúng model ấy.** Nếu model ghim tạm hết lượt hay mất đăng nhập, lượt chat tạm chạy bằng model chính, rồi tự trở lại model đã ghim khi nó dùng lại được.
- **Link file có số dòng (dạng `agents/x.md#L66-L75`) mở đúng file.** Câu trả lời hết bị gắn nhầm cảnh báo "không tìm thấy file trong brain".
- **Hội thoại Messenger hiện tên khách thay vì một dãy số.** Khi Meta không cho đọc hồ sơ, Naota lấy tên từ cuộc trò chuyện của Trang, và tự thử lại sau 10 phút nếu lần trước không lấy được.
- **Cúp máy khi Naota còn đang làm việc được giao trong cuộc gọi thì việc không bị bỏ.** Naota làm nốt rồi gửi kết quả vào khung chat của cuộc gọi, kèm thông báo.
- **Đường gọi Tự động không còn tự đổi sang ChatGPT Live chỉ vì trên máy có sẵn phiên Codex.** Chỉ khi ChatGPT là model chính hoặc đã được kết nối ở trang Models thì ChatGPT Live mới được chọn.
### Cải thiện
- **Các dòng hệ thống Naota gắn dưới câu trả lời không còn xưng cứng "mình".** Dòng theo dõi việc chạy nền, đính chính lời hẹn, nhắc trí nhớ, link không thấy file viết không đại từ, nên không lệch với cách xưng hô đã chọn.

## [1.39.0] - 2026-11-15
### Thêm mới
- **Ô "Ghi nhớ đăng nhập trên máy này" ở màn đăng nhập.** Để tích như cũ thì máy này giữ đăng nhập 30 ngày. Bỏ tích khi dùng máy của người khác: đóng trình duyệt là thoát, để yên 4 giờ hoặc quá 24 giờ Naota cũng tự đăng xuất.
- Trên trang Bảo mật, thiết bị đăng nhập theo kiểu không ghi nhớ được đánh dấu riêng.
- **Chạm vào đoạn trích là cuộn về đúng câu gốc.** Bạn trích một câu trong câu trả lời dài để hỏi tiếp, về sau chạm vào đoạn trích ấy trong tin của mình thì khung chat tự cuộn lên đúng câu đó và tô sáng nó vài giây.
- Câu gốc nằm ở phần tin cũ chưa tải thì Naota tự tải thêm để tìm. Chạy ở cả khung chat chính lẫn trang Nhóm.
### Sửa lỗi
- **Bảng chọn model mở ngay sát nút model.** Trước kia khi khung soạn tin cao (có file đính kèm, gõ nhiều dòng), bảng bị đẩy lên xa nút, danh sách dài còn mất vài dòng đầu. Nay bảng chọn model, mức suy nghĩ, hạn mức gói và menu "+" đều mở sát hàng nút, lúc nào cũng nằm gọn trong màn hình.
- **Trang Nhóm cũng thế với menu "+"**, gồm cả bảng chọn thư mục và GitHub mở ra từ menu ấy.
- **Nút "Đẩy lại" và dấu chấm than ở thẻ GitHub không còn kẹt mãi.** Việc đã lỡ lưu một tên nhánh bị trùng trên GitHub (từ trước bản sửa trước) vẫn cứ đẩy vào đúng tên đó, nên lần thử lại nào cũng báo "có commit mà máy này không có". Giờ khi chưa đẩy lên được lần nào, Naota chọn lại tên nhánh còn trống (hoặc theo nhánh đang mở ở máy), đẩy lên và mở PR, dấu chấm than tự tắt.
- **Việc GitHub thứ hai trong một khung chat không còn kẹt ở bước đẩy lên.** Tên PR và tên nhánh giờ lấy từ chính câu yêu cầu, bỏ qua các dòng ngữ cảnh như "[NGỮ CẢNH GIAO DIỆN: ...]", nên mỗi việc có tên riêng. Nếu tên đã có người dùng ở máy hay trên GitHub, Naota tự thêm -2, -3 rồi đẩy lên, không còn dừng với câu "có commit mà máy này không có, Naota không ghi đè".
- **Kết nối Google Workspace làm được việc thật trên Form, Drive và Sheets.** Trước đây thẻ chỉ bật bộ công cụ rút gọn, nên Naota không sửa được câu hỏi Form, không đọc câu trả lời, không xem thư mục Drive, không đổi tên hay chép file, không thêm tab hay ghi nối dòng vào Sheets. Giờ đủ cả, không phải đăng nhập Google lại.
- Sau khi cập nhật, các kết nối tạo từ trước tự có bộ công cụ đầy đủ.
- **Sửa compose trong hPanel rồi bấm Deploy không còn bị chặn.** Bản 1.37.0 làm file Hostinger dài 33.167 ký tự, quá trần 32.768 của hPanel. File giờ còn chưa tới 30.000 ký tự, phần bảo vệ cập nhật vẫn chạy y như cũ.
- Mở Naota lần đầu trên một trình duyệt mới không còn hiện nhầm dòng đỏ "Phiên đăng nhập đã hết hạn".
- **Lịch nhắc ở mức chỉ đọc nay xem được Việc của tôi.** Trước kia lịch nhắc kiểm tiến độ báo "không kiểm tra được". Nay nó đọc được danh sách, còn muốn thêm, sửa, xoá, tích thì vẫn phải có quyền ghi.
### Bảo mật
- **Chia sẻ file hay lịch cho người khác cần Toàn quyền.** Cũng vậy với xoá cả một tab, danh sách việc hay nhóm danh bạ, tạo bộ lọc Gmail và xuất bản Apps Script. Ở mức Chỉ đọc, Naota không chép được file Drive hay ghi dòng vào Sheets.

## [1.38.0] - 2026-11-14
### Thêm mới
- **Gửi tin Zalo dạng trả lời có trích dẫn.** Khi bạn bảo Naota trả lời đúng một tin cụ thể, tin gửi đi hiện kèm khung trích tin gốc, giống bấm "Trả lời" trong Zalo. Chỉ trích được tin chữ. Kết nối Zalo tự chuyển sang naota-zalo 1.11.0 ở lần chạy tới.

## [1.37.0] - 2026-11-13
### Thêm mới
- **Model Claude mới tự hiện trong trình chọn model.** Naota đọc thêm danh mục model mà Claude Code tải về từ Anthropic, nên model vừa ra (bản CLI đang cài chưa ghi sẵn tên) cũng hiện ngay, không phải chờ bản Naota mới ghi thêm tên.
- **Thư mục cũng chọn làm tài liệu được.** Ở phần Thêm file của dự án, cộng sự, cuộc trò chuyện và nhóm (khi tạo nhóm và trong tab Thông tin), ô tìm nay hiện cả thư mục trùng tên, kèm icon thư mục riêng. Bấm Thêm là gắn nguyên thư mục, khỏi chọn từng file.
- **Naota biết trong thư mục có gì.** Thư mục chưa ghim thì Naota thấy đường dẫn và tự mở file bên trong khi cần. Ghim thì danh sách file trong thư mục được nạp sẵn vào mỗi lượt. Thư mục thêm vào nhóm được ghim sẵn.
- **An toàn hơn cho thư mục.** Hàng thư mục không có nút xoá khỏi bộ não, chỉ có gỡ khỏi danh sách. Bấm vào tên thư mục là mở nó ở trang Tệp tin.
- **Project tự học ngữ cảnh.** Trong lúc làm việc ở một project, Naota tự ghi lại điều bền và riêng của project (sự thật, quyết định đã chốt, thuật ngữ) và dùng lại ở mọi cuộc sau trong project. Xem, sửa, xoá ở tab mới "Đã học". Ô Hướng dẫn vẫn là của bạn: Naota chỉ sửa khi bạn bảo thẳng.
- **Thả tài liệu vào chat là đủ.** File hay link dùng lâu dài được Naota tự gắn vào project kèm một dòng nói nó chứa gì, nên nó mở đúng tài liệu mà không cần ghim cả file.
- **Cộng sự và nhóm cũng mô tả được tài liệu.** Khi bạn chat riêng với một cộng sự, nó tự gắn và tự mô tả tài liệu của nó. Tài liệu nhóm có dòng mô tả để mọi thành viên cùng đọc.
### Sửa lỗi
- **Repo riêng tư gắn vào chat hết hỏng khi nhánh chính có file mới.** Trước kia repo riêng tư chỉ gắn được ở lần đầu. Cứ nhánh chính thêm hay đổi file là chat mới báo `could not fetch ... from promisor remote`.
- **Repo riêng tư cũng đổi được nhánh gốc của chat.** Lỗi trên từng làm nút Đổi nhánh và việc tạo lại nhánh sau merge bị hỏng; nay cả hai đều đã sửa.
- **PR của repo riêng tư bị xung đột giờ được Naota tự gộp lại.** Trước đây vòng sửa xung đột dừng ngay ở bước tải nhánh chính, vì phần chạy lệnh của AI không có quyền vào GitHub. Giờ Naota tự tải nhánh chính về trước, AI chỉ còn việc gộp và giải quyết xung đột.
- **Mất mạng lúc đó thì Naota chờ rồi thử lại.** Vòng sửa không còn bị tiêu mất vào một lần gộp chắc chắn hỏng; thẻ repo ghi rõ lý do đang chờ.
- **Bộ kiểm tra tự động xanh trở lại.** Hai bản cập nhật GitHub vừa rồi vào cùng lúc làm một bài kiểm tra báo đỏ sai; bài đó đã được viết lại. Cách Naota chạy không đổi gì.
- **Vòng sửa xung đột chạy được trên máy chưa khai tên và email cho git.** Trên máy chủ mới hoặc trong Docker, lệnh gộp nhánh của AI dừng ngay với lỗi `empty ident name`. Giờ mỗi repo gắn vào chat có sẵn danh tính, là tài khoản GitHub bạn đã kết nối.
- **Commit do AI tự tạo trong repo đó giờ đứng tên giống commit của Naota.** Nếu bạn đã tự khai tên và email riêng cho repo thì Naota giữ nguyên.
- **Dùng lâu không bị chậm dần nữa.** Trước kia mỗi lần mở trang Trò chuyện, trình duyệt vẫn giữ trang cũ trong bộ nhớ, càng chuyển trang nhiều máy càng nặng. Nay trang cũ được dọn hết.
- **Màn Đồ thị hết giật.** Đồ thị ghi nhớ vị trí các chấm nên lần mở sau hiện liền, khỏi tính lại từ đầu (với bộ não 2.600 ghi chú, lần đứng hình lâu nhất giảm từ hơn 1 giây xuống chừng 0,2 giây). Chấm vừa rê chuột qua cũng không còn sáng mãi và bị vẽ liên tục khi chuột đã đi chỗ khác.
- **Bộ cài Windows không còn bị thay file mới vô cớ.** File `Naota-Setup.exe` chưa ký số nên trình duyệt và trình diệt virus chỉ nhận ra nó qua mã băm. Trước đây cứ sửa script cài (kể cả script của Linux) là file bị thay, và mỗi lần thay thì Edge lại báo "isn't commonly downloaded" từ đầu. Giờ file chỉ đổi khi chính bộ cài thay đổi.
- **Hướng dẫn cài nhanh thêm cách xử lý khi bị chặn.** Có thêm bước bấm **Keep anyway** lúc Edge hay Chrome không cho lưu file, và một dòng lệnh cài không cần file exe dành cho máy bị trình diệt virus hoặc Smart App Control chặn.
- **Dùng Team nhiều không còn làm rớt kết nối tới máy chủ.** Team càng chạy nhiều lượt thì mỗi lần mở team Naota càng lâu mới cộng xong mức dùng của nó: team vài nghìn lượt mất cả phút, trang chờ quá 30 giây thì báo mất kết nối rồi gọi lại, và cả máy chủ đứng theo. Giờ việc này nhanh hơn khoảng 100 lần và không bao giờ chạy chồng lên nhau.
- **Mỗi lần gọi model không còn làm máy chủ khựng.** Sổ mức dùng từng giữ một dòng cho mỗi lần Team gọi model suốt 30 ngày và bị ghi lại toàn bộ sau mỗi lần gọi, nên file phình tới hàng chục MB, chat thường cũng chậm theo. Naota tự dọn file này lúc khởi động, số liệu mức dùng giữ nguyên.
- **Trang Nhiệm vụ không còn khựng theo chu kỳ khi đang xem.** Trước kia cứ 30 giây (5 giây nếu có việc đang chạy) trang vẽ lại cả danh sách dù chẳng có gì mới, khiến màn hình đứng một nhịp và mất vị trí đang rê chuột. Nay không có thay đổi thì không vẽ lại.
- **Naota không còn đứng hình khi đĩa của máy chủ trả lời chậm.** Trên VPS, mỗi lần đĩa chậm vài giây là mọi trang, bot và kết nối cùng đứng theo, có lúc máy chủ bị coi là sập. Nặng nhất ngay sau khi cập nhật. Giờ các việc chạy liên tục (kiểm tra đăng nhập, hub MCP, bot, link chia sẻ) không còn phải chờ đĩa.
- **Cập nhật bản Docker xong, các nguồn MCP khỏi phải tải và cài lại từ đầu.** Phần đã cài được giữ trên ổ dữ liệu, nên lúc vừa khởi động lại máy chủ không bị dồn việc. Riêng lần lên bản này vẫn phải cài lại một lần cuối.
- **Lúc khởi động, Naota mở các nguồn MCP theo từng nhóm nhỏ** thay vì tất cả cùng lúc, để máy chủ nhỏ không bị quá tải.
- **Nhóm hết hiện hồ sơ của một cá nhân.** Trước kia ô ghi chú của nhóm Zalo lại hiện hồ sơ người nhắn đầu tiên trong nhóm, cứ như cả nhóm là một khách. Nay nhóm có ghi chú của riêng nhóm, sửa ở đó không chạm tới hồ sơ của ai.
- **Bình luận trên Facebook, Instagram, Threads không được ghi vào hồ sơ.** Người bình luận không nhắn tin với shop, nên A.I. thôi ghi hồ sơ từ các luồng bình luận, và bot trả lời công khai cũng không đem theo hồ sơ học được từ chat riêng.
- **Thẻ OpenAI Compatible và Claude Compatible không còn báo "Chưa lấy được danh sách model" oan.** Naota đọc được danh sách model của nhiều kiểu cổng hơn, và Base URL gõ thiếu `/v1` thì tự tìm đúng địa chỉ. Máy nâng cấp từ bản cũ cũng tự hiện lại model.
- **Tên model bạn tự gõ lúc nào cũng có trong bảng chọn**, cả khi cổng có danh sách riêng hay tạm thời không trả về danh sách.
- **Lúc thật sự không có danh sách, bảng chọn giải thích lý do** (sai địa chỉ, key bị từ chối, cổng không báo model) và có đường bấm sang trang Models để sửa. Sửa xong mở lại là thấy liền, không phải đợi vài phút.
- **Key vừa kết nối không còn tự biến mất** nếu đúng lúc đó Naota đang tải danh sách model của một thẻ khác.
- **Bấm dừng ghi âm là có phản hồi liền.** Vừa bấm, thanh ghi đã chuyển sang "Đang viết lại câu cho đúng", đoạn ghi âm được gửi đi nghe lại ngay, không đợi trình duyệt tắt mic xong.
- **Bước viết lại câu nhanh hơn hẳn.** Lớp sửa từ trước đây có khi mất vài giây, giờ chỉ vài phần trăm giây. Model nhanh không còn "nghĩ" hết lượt rồi trả về câu rỗng. Máy chạy gói đăng ký thì model chính nghĩ ở mức thấp nhất cho việc này.
- **Đọc đoạn dài không bị mất chữ nữa.** Trước kia câu dài quá khoảng 2.000 ký tự bị cắt cụt sau bước viết lại, giờ giữ đủ từng chữ.
- **Bớt đổi nhầm chữ thường thành tên riêng.** "đã viết" không còn thành "Naota", "cần và" không còn thành "Canva".
- **Nhận câu gợi ý rồi xóa bớt, gợi ý vẫn còn.** Trước kia nhấn Tab nhận cả câu (hay nhận hết từng chữ) rồi xóa vài chữ thì phần gợi ý mất luôn. Nay xóa tới đâu, phần còn lại hiện màu xám tới đó. Xóa sạch ô chat thì câu gợi ý hiện lại đầy đủ. Chỉ khi bạn gửi tin, gợi ý mới mất.
- **Trên máy tính cũng có dấu > sau câu gợi ý.** Trước kia chỉ điện thoại mới có dấu này. Nay trên máy tính, bấm chuột vào dấu **>** ngay sau chữ cuối là nhận cả câu.
- **Naota không còn biến mất (lỗi 404) sau khi cập nhật.** Trên VPS ổ đĩa chậm, Watchtower hết giờ đúng lúc đang xoá container cũ, bỏ dở mà không dựng bản mới, nên Naota mất hẳn khỏi Docker cho tới khi Redeploy.
- Thêm container canh gác `naota-guard`: thấy Naota biến mất hay bị dừng giữa chừng quá 2 phút là tự dựng lại (lên đúng bản mới) hoặc bật lại. Naota bạn tự bấm dừng thì nó để yên.
- Mỗi lần cập nhật bằng nút bấm được 30 phút, thay cho 10 phút như trước. Phải Redeploy một lần để nhận file compose mới.
### Cải thiện
- **Mở Naota nhanh hơn rõ rệt.** Màn "Đang khởi động Naota…" trước đây luôn đứng đủ 4 giây trên máy có hơn một trang cuộc chat, dù dữ liệu đã về sau khoảng 1 giây. Giờ dữ liệu về là app hiện ngay. Đồ thị bộ não cũng không còn được dựng ngầm khi bạn mở thẳng vào Trò chuyện hay Cộng sự.
- **Để yên thì Naota gần như không tốn máy.** Vành của linh vật, nền sao và đồ thị không còn bắt trình duyệt làm việc 60 lần mỗi giây khi không có gì thay đổi, nên cuộn và gõ mượt hơn, máy đỡ nóng.
- **Trang Nhiệm vụ mở mượt hơn rõ rệt.** Trước kia mỗi lần mở, trang vẽ lại cả danh sách hai lần, dựng luôn cả bản máy tính và bản điện thoại. Nay chỉ vẽ một lần, đúng bản đang hiện. Thử với 170 việc trên máy chậm: lần đứng hình giảm từ 0,45 giây xuống chừng 0,1 giây, còn trên điện thoại gần như hết.
- **Trang Cộng sự mở nhanh hơn.** Trước kia mỗi lần mở trang, danh sách trợ lý bị vẽ lại năm lần, nay chỉ một lần, nên lúc trang vừa hiện thì rê chuột và cuộn không còn giật.
- **Gõ tìm việc hết bị trễ chữ.** Danh sách chỉ lọc sau khi bạn dừng gõ một nhịp ngắn, không vẽ lại sau mỗi chữ nữa.
- **Gõ chữ đầu tiên, câu gợi ý vẫn còn đó.** Khi bạn gõ đúng theo câu gợi ý, phần chưa gõ tiếp tục hiện chữ xám ngay sau chỗ bạn dừng, dù bạn gõ không dấu hay mới gõ được nửa chữ. Bấm **Tab** để nhận cả phần còn lại, bấm **mũi tên phải** để nhận từng chữ một. Hàng nút trên điện thoại đã bỏ nút Tab: thay vào đó là dấu **>** nhỏ nằm sát chữ cuối của câu gợi ý, chạm một cái là nhận câu.
- **Gõ khác đi thì Naota đoán nốt câu.** Dừng gõ một nhịp, Naota viết tiếp phần còn lại của câu bạn đang gõ theo ý mới của bạn, giống gợi ý chữ trên iPhone. Máy có key API (Groq, OpenAI...) thì gần như tức thì. Chỉ dùng gói thuê bao thì chậm vài giây và tối đa 5 lần mỗi lượt, để không ăn vào hạn mức.
- **Câu gợi ý dài không bị cắt nữa.** Ô chat tự nới chiều cao cho vừa cả câu, trên điện thoại hết cảnh đứt ngang dòng. Có ở chat chính lẫn trang Nhóm.
- **Một lần bấm duyệt được nhiều nhóm đang chờ bot.** Bảng Tình trạng của bot nay cho mỗi nhóm hoặc người đang chờ một ô tích, kèm **Chọn tất cả** và thanh nút chung **Cho phép** / **Bỏ qua**. Trước kia có chín nhóm chờ thì phải mở bảng và bấm đủ chín lần.
- **Bấm xong bảng vẫn mở.** Sau khi duyệt một loạt, bảng giữ lại các dòng chưa xử lý. Trên nút có sẵn số dòng đã tích, chẳng hạn "Cho phép (9)".
- **Điện thoại đọc dễ hơn.** Chữ tên nhóm lớn hơn, bấm chỗ nào trên dòng cũng được, và thanh nút luôn ở gần ngón tay dù danh sách dài tới đâu.
- **Hàng nút dưới ô chat không còn nút chữ "Tab".** Việc đó dấu **>** đã lo, nên hàng nút chỉ giữ những nút có từ trước (thêm file, model, mức suy nghĩ, mic, gửi). Trên bàn phím, phím Tab vẫn nhận câu gợi ý như thường.
- **Gom file, thư mục và link vào chung tab "Tài liệu".** Mỗi loại có biểu tượng riêng để nhận ra, nút Thêm tài liệu cho dán cả link, và khung bớt đi một tab.
### Bảo mật
- **Hook và cấu hình git trong repo không còn đọc được token GitHub.** Trước đây một hook nằm trong bản clone (ví dụ do `npm install` kiểu husky cài, hoặc do model tạo) chạy đúng lúc Naota tải về hay đẩy code và thấy được token. Giờ các lệnh git có mang token của Naota bỏ qua mọi hook của repo.
- **Token chỉ đi tới đúng repo trên GitHub.** Nếu cấu hình git của bản clone bị sửa để lái kết nối sang nơi khác (đổi `origin`, `insteadOf`, proxy), Naota dừng lại và nói rõ dòng nào cần gỡ, thay vì gửi token đi.
- **Thay đổi cần biết:** hook `pre-push` của repo không còn chạy khi Naota đẩy code (bộ kiểm tra của Naota và CI vẫn chạy như cũ). Repo dùng Git LFS: file LFS mới tạo trong chat chưa được tải lên theo lần đẩy.

## [1.36.0] - 2026-11-13
### Thêm mới
- **Agent chọn ChatGPT giờ chạy đúng bằng ChatGPT trong workflow nền giới hạn công cụ.** Trước đây các bước đó luôn chạy bằng Claude Code dù bạn chọn ChatGPT. Bước chỉ được gọi đúng danh sách công cụ của nó, giữ mức quyền của việc, không có lệnh máy, web hay tác tử con.
- Nếu máy chưa có Codex, bước đó tự chạy bằng Claude Code như cũ và không hiện lỗi.
- **Gắn tài liệu cho team ngay lúc tạo.** Trong hộp Tạo team có mục mới "Thêm tài liệu cho team (file, link)": tìm theo tên file đã có trong brain, tải lên từ máy, hoặc dán link. Ngay từ tin đầu, cộng sự trong team đã đọc được những tài liệu đó.
- **File có sẵn trong brain thì khỏi tải lên lần nữa.** Ở tab Thông tin của từng team có ô tìm file trong brain, bấm Thêm là xong. File giữ nguyên vị trí, không sinh bản sao.
- **Một team làm nhiều việc cùng lúc được.** Trước kia mỗi team chỉ chạy một việc mỗi lúc, nên cộng sự này phải đợi cộng sự kia làm xong. Nay tối đa 3 việc chạy song song nếu chúng của các cộng sự khác nhau.
- **Các việc của cùng một cộng sự vẫn làm lần lượt**, đúng thứ tự trong hàng chờ. Việc do người điều phối lên kế hoạch cũng theo cách đó.
- **Cần việc sau đợi kết quả việc trước thì ghi rõ trong yêu cầu.** Khi việc có câu như "sau khi ... xong", "lần lượt" hoặc "theo thứ tự", nó sẽ đợi mọi việc xếp trước nó xong mới chạy, và việc phía sau không được chen lên.
- **Team mới làm việc đến khi xong hẳn.** Team tạo ở bản này bỏ trần số lần trả lời và số bước cho từng việc, nên việc không còn dừng giữa chừng để chờ bấm "Cho thêm lượt". Bù lại, việc khó có thể tốn nhiều token hơn. Trần số lần trả lời mỗi ngày của team vẫn như cũ, và việc vẫn tự dừng khi hai kết quả ra giống hệt nhau.
- Team có từ trước vẫn giữ giới hạn cũ. Muốn thay đổi thì mở Nâng cao, tới mục Giới hạn của team, tích "Không giới hạn" hoặc gõ lại con số.
### Sửa lỗi
- **Tạo ảnh ChatGPT không báo "không có tài khoản" khi mọi tài khoản đang nghỉ vì hết lượt chat.** Naota vẫn thử tài khoản đang bật đầu tiên, như trước khi có xoay tài khoản. Tài khoản đã tắt thì vẫn không được dùng.
- **Mở một Team đã chat nhiều giờ không còn làm cả app chậm lại.** Trước đây, mỗi lần mở Team trên màn hình rộng là tab Thông tin tự mở, và máy chủ đọc lại toàn bộ tin nhắn của nhóm để dò file và link. Nhóm càng dài càng chậm, và trong lúc đó tải tin nhắn, chuyển nhóm, gửi tin đều phải chờ. Giờ máy chủ nhớ kết quả, lần sau chỉ đọc tin mới. Đo với nhóm 3.000 tin: từ 1,5 giây mỗi lần mở còn 0,003 giây.
- Mục Tài liệu của cuộc trò chuyện dài cũng nhanh lên, do dùng chung cách đọc đó.
- **Bật tiết kiệm token thì phiên chat mới với Claude Code hết phải ghi lại cả cache.** Trước kia có một dòng giờ thay đổi mỗi phút, cùng phần ký ức chọn theo câu hỏi, nằm trong phần prompt được cache, nên phiên mới nào cũng phải ghi lại chừng 25 nghìn token. Giờ phần đó đi theo tin nhắn đầu tiên của phiên, còn prompt không đổi giữa các phiên.
- **Quy ước ghi ở trang Hồ sơ giờ tới được model cả khi bật tiết kiệm token.** Trước đây ở các mức tiết kiệm (kể cả mức mặc định) hồ sơ bị bỏ cùng với mục lục ký ức, nên cách xưng hô hay cách trình bày bạn đặt một lần cho mọi brain chỉ có tác dụng khi tắt tiết kiệm.
- **Phần kiểm tra Messenger nay bắt được lỗi webhook không vào được.** Trước kia dòng nào cũng báo ổn dù đường HTTPS đã chết, nên bot im mà không ai biết lý do.
- **Khi link nhanh đổi địa chỉ, nút Sửa tự trỏ về địa chỉ đang chạy**, không đổi đường dẫn nhận tin, và chỉ lưu khi Meta đã xác minh xong.
- **Vòng hạn mức hết đỏ ngay khi gói dùng lại được.** Trước đây bạn đặt lại gói trên trang nhà cung cấp rồi mà vòng vẫn đỏ 100% và việc Naota tự làm vẫn nghỉ, cho tới giờ làm mới cũ.
- **Hiểu được giờ mở lại có kèm năm.** Câu báo như "try again at Nov 13th, 2026 3:32 PM" trước kia bị xem là không rõ khi nào mở lại, giờ hiện ra đúng giờ.
- **Vòng hạn mức chuyển đỏ cả khi việc nền bị từ chối vì hết lượt.** Trước kia chỉ lượt chat mới được tính, nên việc nền xài hết gói mà vòng vẫn còn xanh.
- **Lỗi "SDK engine: ProcessError... Check stderr output for details" nay có lý do rõ ràng.** Nếu Claude Code thoát trước khi kịp trả lời, khung chat hiện đúng câu nó in ra, không còn một dòng khó hiểu chẳng biết làm gì.
- **Ba ca hay gặp có luôn cách xử lý:** Naota chạy bằng tài khoản root, cấu hình nguồn dữ liệu (MCP) hỏng, và Claude Code trên máy quá cũ.
- **Việc nền chạy dự phòng bằng đúng model bạn chọn trên thẻ.** Trước đây lựa chọn đó bị bỏ qua: khi model việc nền hết lượt và việc rơi sang Claude Code, nó chạy model mặc định của CLI, thường là model tốn hạn mức nhất. Thẻ chưa chọn model thì vẫn chạy như cũ.
- **ChatGPT (hay Claude, Grok) mất đăng nhập thì Naota tự chuyển sang model khác đã kết nối.** Trước đây chỉ khi hết lượt mới chuyển, còn mất đăng nhập thì lượt nào cũng báo lỗi cho tới khi bạn đăng nhập lại.
- **Bot trả lời khách và trợ lý có model riêng cũng được áp dụng.** Bot hoặc trợ lý chọn model ChatGPT sẽ dùng model chính để trả lời trong lúc ChatGPT chưa đăng nhập lại, nên khách hết gặp lượt bị hỏng.
- **Có báo rõ để bạn biết.** Khung chat hiện dòng "Đang dùng ... vì ChatGPT mất đăng nhập", ô chọn model gắn nhãn "Mất đăng nhập", và chuông có một thông báo nhắc đăng nhập lại ở trang Models. Đăng nhập xong là dùng lại model cũ ngay.
- **Quy ước ở trang Hồ sơ giờ có tác dụng cả với câu trả lời đi đường tắt.** Trước đây còn sót: lời chào, lời cảm ơn (ở mọi mức) và câu hỏi đơn giản ở mức Siêu tiết kiệm vẫn được trả lời mà không có hồ sơ, nên Naota có thể xưng hô sai ngay ở câu chào đầu tiên.
- Trên bộ não dùng API key, câu trả lời gom từ dữ liệu vừa đọc cũng làm theo hồ sơ.
- Để trống hồ sơ thì mọi thứ như cũ. Hồ sơ dài tối đa (4.000 ký tự) khiến một lượt đi đường tắt tốn thêm chừng 1.400 token.
- **Menu "..." trên thẻ bot lúc nào cũng có mục Bộ phán xử.** Trước kia mục này chỉ xuất hiện khi bot bật chế độ Tự đánh giá, nên nhiều người không tìm ra.
- **Khi bot chưa bật Tự đánh giá, bảng báo rõ là bộ phán xử đang nghỉ**, có nút Sửa để bật, chứ không hiện danh sách trống.
### Cải thiện
- **Màn "Đang khởi động Naota…" nhường chỗ cho app nhanh hơn.** Dữ liệu trang đầu về xong là màn này tắt gần như ngay.
- **Máy tải dữ liệu chậm hết bị che màn tới 12 giây.** Trang đầu mở xong mà danh sách chưa tải xong thì 4 giây sau app hiện ra, phần nào còn dở tự có dòng "Đang tải" riêng giống các trang khác.
- **Tìm file theo tên trúng hơn.** Gõ nhiều từ như "bảng giá" cũng tìm ra `bang-gia-dich-vu.md`: chỉ cần tên file có đủ các từ, không cần đúng dấu gạch hay thứ tự từ. Có ở mọi ô tìm file theo tên, kể cả ngăn Tài liệu của cuộc trò chuyện.
- **Dải việc trên đầu khung chat liệt kê hết các việc đang chạy**, không phải chỉ một việc.
- Cần quay về kiểu từng việc một thì đặt biến môi trường `NAOTA_TEAM_JOBS=1`.
- **Tab cài đặt của Team bớt rối.** Phần hiện ngay chỉ giữ những thứ bạn cần quyết cho team: thành viên, mục tiêu, người điều phối được tự quyết tới mức nào, hành động ra ngoài có phải duyệt không, tên và trạng thái team.
- **Nghiệm thu và mức dùng dời vào mục Nâng cao**, chung chỗ với các con số giới hạn và quyền chi tiết. Không mất gì cả, mở Nâng cao vẫn thấy đủ như cũ.
- **Mục tiêu của team nay nằm ngay bên dưới danh sách thành viên.**
### Bảo mật
- **Công cụ Facebook và Meta Ads không còn đưa token cho AI.** Link "trang sau" và thông báo lỗi của Facebook có kèm token truy cập; nay Naota gỡ token trước khi trả kết quả cho model. Dữ liệu bài viết, bình luận và con trỏ phân trang giữ nguyên.

## [1.35.0] - 2026-11-13
### Thêm mới
- **Ô chat tự đánh số thứ tự.** Nếu dòng trên là `1. ...`, xuống dòng sẽ tự có `2. `, như trong Claude. Trên điện thoại xuống dòng bằng Enter, trên máy tính bằng Shift+Enter (Enter trên máy tính vẫn để gửi). Áp dụng ở chat chính, Nhóm, Hội thoại và ô chạy thử chatbot.
- Ở mục còn trống mà xuống dòng thêm lần nữa thì số tự bỏ đi để khép danh sách. Chèn dòng vào giữa thì các số phía dưới tự cộng thêm.
- **Ghim được thư mục lên đầu cây Vault.** Bấm nút ba chấm cạnh thư mục rồi chọn "Ghim lên đầu". Thư mục nằm nhiều tầng bên trong cũng ghim được, khỏi mở từng tầng mới tới.
- **Thư mục luôn mở sẵn.** Cũng trong menu đó, chọn "Luôn mở sẵn" thì mỗi lần mở Naota thư mục ấy đã xổ ra, ví dụ thư mục wiki.
- **Lưu theo từng brain, trên máy chủ.** Điện thoại và máy tính thấy cùng một cây, bản chạy trên VPS cũng dùng được. Đổi tên thư mục trong Naota thì ghim vẫn đi theo.
- **Bot Zalo chính thức nhận được file.** Khi Zalo chuyển file cho bot, Naota tải về và đọc luôn PDF, Word, Excel và file chữ, gửi kèm câu hỏi là trả lời theo file.
- **Bot không còn lặng im.** Zalo chưa có kiểu tin file riêng cho bot, nên khi Zalo gửi tới mà không có nội dung, bot nói rõ là chưa nhận được và xin khách gửi ảnh chụp hoặc dán chữ vào. Trước kia bot không nói gì.
- **Chatbot nay trả lời trên WeChat.** Trong Chatbot, mục Thêm kênh có thêm **WeChat**: bot chuyên trách sẽ trả lời người theo dõi WeChat Official Account của bạn, mọi cuộc chat dồn về chung Hộp thư và bạn vào tiếp quản được như với kênh khác.
- **Cài đặt gọn.** Form hiện sẵn địa chỉ webhook và Token để dán sang WeChat; bên Naota chỉ cần dán AppID và AppSecret. Bấm Kiểm tra là biết ngay IP nào cần thêm vào whitelist.
- **Cần biết:** WeChat chỉ cho tài khoản đã xác minh (hoặc tài khoản thử nghiệm) trả lời qua API, trong vòng 48 giờ tính từ tin cuối của khách, và gửi được chữ với ảnh. Các bước làm chi tiết có trong tài liệu 36.
- **Hồ sơ khách hàng.** Khi một cuộc chat riêng lặng chừng 15 phút, model chạy nền tự ghi những điều cần nhớ về khách: tên, cách xưng hô, liên hệ, đang quan tâm gì, đã chốt gì, việc còn dở. Lần tới bot đọc hồ sơ này kèm 30 tin gần nhất nên khỏi hỏi lại, dù khách quay lại sau vài tháng.
- **Ô ghi chú về khách đổi thành mục Hồ sơ khách hàng** trong khung Thông tin ở trang Hội thoại, chứa được tới 4.000 ký tự. Bạn vẫn sửa, viết thêm hoặc xoá trắng được, và phần bạn tự viết được giữ ở lần cập nhật kế tiếp.
### Sửa lỗi
- **Naota Store hiện gói "Trọn bộ".** Gói gồm nhiều loại trong một, như Quản lý khách hàng (CRM), trước đây không nằm ở tab nào nên không tìm và không cài được từ trang Store. Giờ có tab "Trọn bộ" ở cuối hàng tab.
- **Bộ cài Windows không còn đứng yên.** Trước kia bộ cài treo hẳn khi lỗi chờ bấm Enter trong cửa sổ đen bị che khuất, hoặc khi một trình cài phụ (winget, npm, Grok, Antigravity) mãi không xong. Nay mỗi bước có hạn giờ, quá hạn thì bỏ qua để làm bước kế.
- **Tải Git, Python, Node nhanh hơn hẳn** khi máy không có winget.
- **Đọc tiếng Anh vào mic không còn bị tự dịch sang tiếng Việt.** Sau khi bấm dừng, Naota nhờ mô hình viết lại câu cho đúng chính tả, và mô hình đôi khi trả về bản dịch tiếng Việt thay vì câu tiếng Anh đã nói (hay gặp ở câu dài, lần đọc thứ hai). Giờ câu nói bằng tiếng nào thì giữ đúng tiếng đó. Nếu mô hình vẫn dịch, Naota bỏ bản dịch và giữ nguyên lời đã nghe. Áp dụng cho mic ở chat chính, Nhóm, Hội thoại và trình sửa ghi chú.
- **Bot không còn quên khách sau mỗi lần cập nhật.** Trước đây lịch sử chat riêng của bot chỉ nằm trong bộ nhớ tạm, nên Naota khởi động lại là bot gặp khách cũ như người lạ. Giờ bot đọc lại cuộc chat từ Hộp thư, gồm cả câu bạn tự trả lời tay.
- **Đăng nhập được MCP có thông tin OAuth đặt ở máy chủ khác (impact.com).** Trước đây thẻ kết nối báo máy chủ không khai OAuth chuẩn MCP. Nay Naota đọc thông tin đó khi nó nằm trên https công khai, do chính địa chỉ MCP đã khai trả về, và đúng là của địa chỉ đó.
- **Tắt riêng bản tổng hợp Việc của tôi lúc 07:30 khi đã có Morning Brief.** Đặt `agenda_enabled: false` trong `Naota/my-tasks.json` của brain cần tắt. Không thay đổi task, nhắc deadline, lịch hẹn hay thông báo thói quen của brain đó. Mặc định các brain khác vẫn có bản tổng hợp như cũ.
- **Tag bot Zalo trong nhóm không còn bị nhầm là tag người khác sau khi Naota khởi động lại.** Lưu Zalo ID đã xác minh từ tin do chính tài khoản gửi, dùng lại khi khởi động lại và từ chối ID không khớp.
- **Tạo ảnh ChatGPT không mắc kẹt ở tài khoản hết lượt.** Khi tài khoản đang dùng báo lỗi hạn mức, Naota thử tài khoản ChatGPT đã đăng nhập tiếp theo theo thứ tự trong Models. Lỗi khác không tự gửi lại yêu cầu tạo ảnh và tài khoản bị tắt không được sử dụng.
### Cải thiện
- **Cây Vault nay chỉ để một nút ba chấm mỗi dòng.** Các việc tạo file, tạo thư mục, ghim, tải về, đổi tên, xoá đều gom vào menu bấm ra, nhờ vậy tên file không bị nút che, nhất là trên điện thoại.
- **Cài trên Windows hết bật cửa sổ đen riêng.** Cửa sổ Setup hiện luôn tiến trình cài: dòng "Bước 2/5", thanh chạy không ngừng và một khung ghi lần lượt việc đang làm.
- **Setup báo lỗi tại chỗ.** Hỏng ở bước nào thì Setup nói rõ thiếu thứ gì, kèm đường dẫn nhật ký, và trang cuối không báo "đã cài xong" khi thật ra chưa xong.
- **Với chat riêng, bot đọc lại 30 tin gần nhất chứ không phải 20.** Có hiệu lực ở mọi kênh bot (Zalo Bot, Zalo cá nhân, Telegram, Messenger...). Nếu cuộc chat có tin quá dài, bot bỏ bớt từ tin cũ nhất. Với nhóm, bot vẫn đọc 30 tin trước tin đang hỏi như trước.
- **Chỉ chat riêng mà bot đã trả lời mới có hồ sơ.** Nhóm và các cuộc chat của bạn bè, người nhà trên nick Zalo cá nhân thì không. Mỗi 5 phút Naota làm tối đa 5 hồ sơ nên không tốn hạn mức dồn dập.
### Bảo mật
- **Bot của chủ không tải thứ gì của người lạ.** Chỉ khi chat đã được bấm Cho phép thì ảnh, tin thoại và file mới được tải về.
- **Tin WeChat giả bị chặn từ cửa.** Naota kiểm chữ ký từng tin, từ chối yêu cầu cũ quá 15 phút, và tài khoản bật Chế độ an toàn thì chỉ nhận tin đã mã hoá.
- **Kết nối Chỉ đọc không còn xin phạm vi dạng `mcp:write`.** Khi đăng nhập theo kiểu Naota tự dò và máy chủ có sẵn phạm vi đọc (vd `mcp:read`), kết nối đặt Chỉ đọc bỏ các phạm vi có tên kết thúc bằng `write`. Kiểm tra tên tool của hub vẫn là lớp chặn chính. Nâng mức quyền sau đó thì phải đăng nhập lại.

## [1.33.0] - 2026-11-11
### Cải thiện
- **Khung chat điện thoại gọn gàng hơn.** Vòng hạn mức, tên model và mức suy nghĩ gom lại thành một viên (ví dụ "Opus 5.5 Medium"), tên model hết bị cắt còn "Op...".
- **Chạm vào viên đó sẽ mở một bảng trượt từ dưới lên**, chứa cả ba thứ: hạn mức gói (mỗi khung là một dòng), thanh mức suy nghĩ cùng Fast mode, và danh sách model có ô tìm. Chọn xong model thì bảng tự đóng; bấm X, bấm vào vùng mờ hay kéo xuống cũng đóng được.
- Trên máy tính vẫn giữ ba nút và ba bảng nhỏ như cũ.
- **Trên điện thoại, nút chọn model chuyển về khung nhập, nằm sát nút mức suy nghĩ** giống bản máy tính. Bấm vào là bảng chọn model mở ngay trên khung nhập, rộng vừa đúng màn hình.
- **Thanh trên cùng bớt rối:** chỉ giữ nút menu, chuông thông báo và nút + hội thoại mới.

## [1.32.0] - 2026-11-11
### Thêm mới
- **Nút "Đúng trợ lý cũ, xác nhận tất cả" theo gói** trên trang Cộng sự. Khi Naota vẫn phải hỏi về nhiều trợ lý của cùng một gói, bấm một lần là xong, không phải mở từng thẻ.
- **Bấm tên file Naota tạo ngoài brain để mở ngay.** Ví dụ một bài giảng nằm trong ~/Documents. Trước đây khung chat chỉ hiện tên file như chữ thường. Giờ đường dẫn đầy đủ thành link, bấm vào là file mở bằng ứng dụng mặc định trên máy, như khi nhấp đúp trong Finder.
- Link chỉ hiện khi bạn dùng Naota ngay trên máy đang chạy nó. Trên VPS, qua tên miền hoặc trong Docker, đường dẫn vẫn là chữ như cũ để bạn sao chép. Link chỉ mở file trong thư mục người dùng. Chương trình và script không được chạy, Naota chỉ mở thư mục chứa chúng.
### Sửa lỗi
- **Cài lại gói Store không còn bắt xác nhận Auto từng trợ lý.** Gỡ rồi cài lại một gói, Naota tự nhận các trợ lý của gói là trợ lý cũ: công tắc Auto, mục tiêu và cuộc trò chuyện giữ nguyên. File bạn tự tạo trùng tên một trợ lý cũ thì vẫn được hỏi như trước.
- **Trợ lý chưa bật Auto, cũng không có mục tiêu nào đang mở, hết báo "Cần xác nhận"** khi file của nó mất đi rồi xuất hiện lại.
### Cải thiện
- **Màn chào mừng: nhập mật khẩu hai lần.** Hai ô không giống nhau thì Naota báo ngay và đưa bạn tới đúng ô cần sửa, chưa tạo tài khoản. Gõ nhầm một ký tự không còn làm mất quyền vào máy mới cài.
- **Thêm nút con mắt để xem mật khẩu.** Bấm một lần thì cả hai ô hiện ra cùng lúc cho dễ so, bấm lại thì ẩn đi.

## [1.31.0] - 2026-11-11
### Thêm mới
- **Hộp thư báo khi câu bot trả lời chưa tới khách trên Zalo cá nhân.** Trước đây câu bot soạn xong là hiện trong Hộp thư như đã gửi, dù Zalo từ chối hay gửi hết giờ. Giờ tin gửi được thì không hiện gì thêm. Tin chưa gửi được, tin chưa rõ kết quả hoặc tin bị bỏ vì khách nhắn thêm sẽ có một dòng nhỏ ngay dưới, kèm lý do. Tin kẹt ở trạng thái đang gửi quá 5 phút tự chuyển thành chưa rõ kết quả.
- **Kết quả tool lớn không còn bị cắt mất phần giữa.** Naota cất bản đầy đủ, đưa cho model phần gọn kèm mã tham chiếu, và model đọc lại đúng phần nó cần. Báo cáo hết thiếu đơn, lại tốn ít token hơn trên mọi bộ não.
- **Tính bằng code, không nhẩm.** Tool `naota_query` tự lật hết các trang rồi cộng, đếm, xếp hạng bằng SQL chỉ đọc. Model lớn hay nhỏ đều ra cùng một con số.
- **Trinh sát bằng model nền.** Việc đọc nhiều nguồn có thể giao cho model việc nền (`naota_scout`), chỉ kết luận quay về khung chat. Trinh sát chỉ đọc, không gửi hay tạo gì.
- **Việc định kỳ nhớ cách lấy số.** Sau hai lần chạy giống nhau ở hai ngày khác nhau, Naota tự lấy sẵn dữ liệu cho lần sau. Chưa chắc về ngày tháng thì chạy như cũ.
### Sửa lỗi
- **Trình kết nối không khởi động được không còn bị báo nhầm là "hết phiên đăng nhập".** Naota nhận lỗi đăng nhập bằng cách tìm số 401 trong câu lỗi, nên khi đường dẫn cài đặt tình cờ có chứa 401, lỗi "không tìm thấy file" hiện thành lời mời bấm Kết nối lại. Giờ 401 (và 502, 503, 504) chỉ được tính khi đứng riêng như một mã lỗi.
- **Khi gỡ gói ở Store, app nói rõ đồ của gói đang ở brain nào.** Cộng sự và skill của gói chỉ được cài vào brain đang mở lúc cài. Trước kia đang ở brain khác mà bấm gỡ là đồ ở brain kia biến mất, còn màn xác nhận không ghi đó là brain nào.
- Khi đồ của gói nằm ở brain khác brain đang mở, thẻ gói cũng ghi rõ điều đó, không chỉ ghi "Đã cài".
### Cải thiện
- **Tìm tool gọn gàng hơn**, và mục Đề xuất trên trang Mức dùng cho thấy kết quả tool đã giữ lại được bao nhiêu bên ngoài hội thoại.

## [1.30.0] - 2026-11-11
### Thêm mới
- **Công cụ hay dùng được ghim sẵn theo từng brain.** Khi brain đấu nhiều nguồn, công cụ phải "tìm rồi mới gọi", tốn thêm một vòng mỗi lần dùng. Giờ Naota tự đếm công cụ nào mỗi brain gọi nhiều nhất và ghim sẵn vài cái (mặc định tối đa 4, Naota Core tự nới tới 8 khi cần): công cụ đã ghim được gọi thẳng. Việc nền như loop được lợi nhiều nhất vì trước đây lần nào cũng phải tìm lại. Không phải cài gì, có thông báo ở chuông khi ghim.
- **Xem và tắt bằng lời.** Hỏi Naota "đang ghim công cụ nào" để xem danh sách kèm số lượt gọi thẳng và số lượt còn phải tìm. Nói "đừng ghim công cụ nữa" để tắt.
- **Model việc nền có chế độ Tự động, và là mặc định.** Trước đây việc nền chạy bằng model mặc định của nhà cung cấp, trên gói thuê bao thường là model mạnh và tốn nhất. Giờ Naota dùng nhà cung cấp của MAIN và chọn sẵn hai model từ danh sách của chính nhà đó: model nhẹ cho việc Naota tự làm (tự học, gợi ý câu tiếp theo, chấm điểm), model bậc giữa cho việc bạn giao chạy nền (nhắc hẹn, loop, Kanban). Trang Models ghi rõ hai model đang dùng. Naota chỉ chọn lại khi danh sách model của nhà đó thay đổi, và báo ở chuông mỗi lần chọn.
- **Từng việc nền tự tìm model vừa sức với nó.** Hai model nói trên chỉ là chỗ bắt đầu. Mỗi nhắc hẹn, mỗi loop, mỗi loại việc Kanban và tự học đều có bậc riêng: hỏng do model yếu thì lần sau lên một bậc, chạy ổn nhiều lần liên tiếp thì thử hạ một bậc, hạ mà không ổn thì trở lại bậc cũ. Lỗi vì hết hạn mức, mất đăng nhập hoặc đứt kết nối không khiến model bị đổi. Lần đổi nào cũng có thông báo ở chuông, ghi kèm lý do.
- **Chỉnh việc nền bằng lời, không có ô cài đặt.** Nói "tiết kiệm token giúp anh", "việc gửi báo cáo phải thật chắc", "báo cáo sáng nay sai rồi" hay "việc nền đang chạy model gì": Naota ghi ý định của bạn cho mọi việc hoặc riêng một việc, điều chỉnh theo, và hoàn lại được một lần đổi model khi bạn bảo.
- **Model bạn tự chọn thì Naota không bao giờ đổi.** Bấm Đổi model ở khối Model việc nền và chọn một model: nó giữ nguyên. Muốn về Tự động thì chọn dòng "Tự động (khuyên dùng)" ở đầu danh sách. Máy đã cài: model nền còn nguyên cấu hình mặc định thì chuyển sang Tự động, bạn từng chọn model khác thì giữ nguyên.
- **Việc Naota tự làm tự nghỉ khi gói sắp hết hạn mức.** Cửa sổ 5 giờ của gói đã dùng từ 80% thì tự học và gợi ý câu tiếp theo chờ tới lúc hạn mức mở lại, phần còn lại để dành cho chat của bạn.
- **Naota Core giữ một vòng cải tiến chung.** Phần nào của Naota muốn tự điều chỉnh thì đăng ký một "núm chỉnh" với Naota Core. Vòng dời núm theo cùng một cách: mỗi lần một bước, trong khoảng cho phép, nhiều nhất một lần mỗi ngày, có ghi lý do, có thông báo ở chuông và hoàn lại được bằng lời. Vòng này chỉ là mã, không gọi model và không chạm vào lượt chat.
- **Tự học tự chỉnh ngưỡng mở mẻ.** Khi phần lớn các mẻ học gần đây không rút ra được gì (thường gặp khi bạn hay hỏi nhanh một hai câu), Naota Core tự nâng số lượt cần có trước khi mở một mẻ; các mẻ có ích trở lại thì tự hạ xuống. Lượt chưa đủ ngưỡng vẫn nằm chờ và được học cùng các lượt sau.
- **Dặn Naota nên học thế nào, bằng lời.** Nói "đừng ghi doanh thu từng ngày thành ghi nhớ" hay "chỉ ghi nhớ quyết định đã chốt": Naota Core giữ thành một bài học và mọi mẻ tự học đọc nó trước. Xem và thu hồi như bài học của mọi trợ lý.
### Cải thiện
- **Danh sách ghim tự đi theo thói quen dùng.** Công cụ để lâu không dùng sẽ tự ra khỏi danh sách, công cụ mới được dùng nhiều sẽ tự vào. Mỗi brain đổi danh sách tối đa một lần một ngày và danh sách có giới hạn kích thước, nên prompt không phình to và phần lưu đệm của nhà cung cấp ít phải làm mới.
- **Điều bạn dặn Naota Core được giữ nguyên.** Một giá trị bạn đặt bằng lời cho bất kỳ núm tự chỉnh nào thì Naota Core không tự đổi lại trong 30 ngày, kể cả sau khi khởi động lại.
- **Mặc định, tự học chỉ học ký ức và wiki.** Học skill tốn thêm một lượt phản biện mỗi mẻ, lại kéo theo phần chấm điểm skill chạy ngầm, đây là chỗ ăn hạn mức nhiều nhất khi bạn không gõ gì. Máy đã cài cũng được tắt một lần; khi cần thì bật lại công tắc Kỹ năng ở trang Tự học.
- **Tự học chạy 15 phút sau sự kiện cuối cùng, một lần cho cả cuộc trò chuyện.** Trước đây cứ 3 lượt chat là một mẻ học, nên một cuộc 12 lượt mở 4 mẻ đọc lại gần như cùng một đoạn. Giờ Naota chờ brain yên 15 phút (bạn hỏi thêm, việc nền chạy xong hay khách đang nhắn với chatbot đều tính lại từ đầu) rồi học một mẻ, mỗi tin nhắn chỉ đọc một lần. Cả ngày không có sự kiện nào thì không học và không tốn gì. Câu "ghi nhớ giúp" vẫn được học sau 30 giây, và brain bận liên tục (chatbot có khách suốt ngày) thì vẫn học sau tối đa 2 giờ.
- **Bỏ trần ngày của tự học.** Trần 40 mẻ và 15 triệu token mỗi ngày không hợp cho cả người dùng nhiều lẫn người dùng ít, và chạm trần thì Naota vẫn chạy mẻ học rồi chỉ không ghi file. Nhịp mới đã giữ số mẻ theo đúng số cuộc trò chuyện.
- **Gợi ý câu tiếp theo và những lượt chỉ cần chữ nhẹ hơn rất nhiều.** Các lượt này (gợi ý câu tiếp theo sau mỗi lượt chat, bộ phán xử, phân loại sự cố, câu nhắc thói quen) không gọi công cụ nào nhưng trước đây vẫn gửi theo cả bộ luật và mô tả công cụ của Claude Code. Theo phép đo có sẵn trong mã cho cùng một câu: gửi kèm thì 27.665 token, không kèm thì 183 token. Nay chúng không gửi kèm nữa.
- **Ghi nhớ học sai được tính vào kết quả.** Một ghi nhớ Naota tự học mà bạn bảo xoá được tính là một lần học sai, nên mẻ học sau tự dùng model mạnh hơn một bậc. Ghi nhớ do bạn tự viết bị xoá thì không ảnh hưởng gì.
- **Một chỗ để xem và hoàn lại.** Hỏi Naota "việc nền và tự học đang chỉnh gì": một câu trả lời gồm model của từng việc nền, các núm đang tự chỉnh, các thay đổi gần đây và bài học về cách học.

## [1.29.0] - 2026-11-11
### Cải thiện
- **Zalo cá nhân: có tin là Naota đọc ngay, không còn quét 20 giây một lần.** Trước đây Naota hỏi Zalo đều đặn cả ngày kể cả khi không có tin nào, và tin trong nhóm phải chờ tới 20 giây bot mới thấy. Giờ tin tới lúc nào Naota đọc lúc đó; ngày không có tin thì không đọc lần nào.
- Không có tin thì Naota không chạy nhịp nào cho Zalo. Tiến trình Zalo bị tắt thì Naota dựng lại ngay và đọc bù. Máy chưa lên bản Zalo mới vẫn chạy theo nhịp cũ, không mất tin.

## [1.28.0] - 2026-11-11
### Thêm mới
- **Lịch nhắc chạy việc giờ gửi theo ảnh mà nó vừa làm ra.** Báo cáo định kỳ bằng ảnh (quảng cáo, doanh số theo mẫu cố định) trước kia chỉ gửi phần chữ tới Zalo Bot và Telegram, còn ảnh thì nằm lại trong brain. Nay ảnh có trong câu trả lời và được tạo ngay trong lượt chạy đó sẽ được gửi cùng, nhiều nhất 4 ảnh một lượt.
- Zalo Bot chỉ nhận được ảnh, nên PDF hoặc bảng tính vẫn như trước. Gửi ảnh lỗi cũng không làm hỏng lượt nhắc: phần chữ vẫn đến nơi.
### Sửa lỗi
- **Trợ lý tạo lại với đúng tên cũ nay xác nhận được Auto.** Thẻ hiện "Auto: Cần xác nhận" mà bấm vào thì cột phải thiếu hai nút "Đúng trợ lý cũ" và "Đây là trợ lý mới", nên không có cách bật lại Auto. Giờ hai nút này hiện ngay bên dưới phần cài đặt của trợ lý.
- **Trang Models hết làm app chậm dần.** Trước kia mỗi lần mở trang lại để lại một lớp theo dõi kéo thả mà không bao giờ gỡ đi. Giờ chỉ dùng chung một lớp.
- **Chatbot chạy bằng gói ChatGPT giờ tự đổi tài khoản khi hết lượt.** Trước kia bot riêng lúc nào cũng gọi bằng tài khoản 1, không theo thứ tự tài khoản ở trang Models, nên hễ tài khoản 1 hết lượt là bot báo lỗi 429 dù tài khoản khác vẫn còn dùng được.
- Bot chỉ chuyển tài khoản khi chưa nói chữ nào và chưa gọi công cụ nào, nhờ vậy khách không bị nhận tin lặp.
- **Claude trả lời lại trên máy Windows cài bằng npm.** Sau khi cập nhật, mọi lượt chat Claude báo "Refusing to execute batch script ...claude.CMD". Naota giờ tự tìm `claude.exe` thật nằm cạnh file đó (hoặc bản cài native, hoặc bản đi kèm SDK) nên không cần cài lại gì. Codex không dính lỗi này.
- **Codex chạy đúng mức suy luận đã chọn ngay sau khi Naota khởi động lại.** Trước đây, cho tới khi có người mở trang Models, bot và việc nền chạy bằng Codex rơi về mức mặc định của Codex (thường là cao) dù đã chọn thấp hay trung bình, nên chậm và tốn lượt hơn.
- **Việc nền chạy bằng Codex không còn bị bỏ cả lượt vì cổng công cụ lên chậm.** Trước đây cổng trả lời chậm hơn 20 giây là lượt nhắc hẹn hay lịch định kỳ đó hỏng luôn, phải chờ tới lần chạy kế tiếp. Giờ Naota chờ cổng tới 45 giây và tự thử lại một lần sau 30 giây. Lỗi này xảy ra trước khi gọi model nên thử lại không tốn lượt và không lặp hành động nào.
- Mục Sửa cấu hình đã hiện lại cho MCP tự thêm có đăng nhập OAuth. Lúc sửa URL, biểu mẫu vẫn giữ đăng nhập và không cho thông tin OAuth chuyển sang máy chủ khác.
- **Claude Fable 5.2 đã có trong ô chọn model.** Trước đây danh sách model Claude chỉ lấy từ bản Claude Code đang cài, nên máy nào Claude Code chưa lên bản mới thì không thấy model mới dù đã cập nhật Naota. Nay danh sách gộp cả model mà bản Naota biết, bản mới nhất đứng trên.
- **Đưa Claude Haiku 5.5 vào danh sách dự phòng và chỉnh lại giá quy đổi** của Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5 ở trang Mức dùng.
- Công cụ tìm thấy qua Hub nay nhận được tham số dưới dạng chuỗi JSON, để không rơi mất trường dữ liệu trên vài cổng tương thích. Tham số sai định dạng bị từ chối trước khi công cụ được gọi; quyền truy cập không đổi.
- **Bot nhóm tự gỡ các nhãn "bỏ lỡ" sai đã học trước đây.** Bản 1.28.0 chặn nhãn sai mới, còn nhãn cũ vẫn nằm trong kho và tiếp tục đẩy bot nói nhiều. Lần mở kho đầu tiên sau khi cập nhật, Naota gỡ nhãn "bỏ lỡ" gắn trên lượt thả cảm xúc, trả lại ngưỡng cho các nhóm bị kéo lệch, và thôi coi nhãn tự suy ra từ tin của chủ là lời chủ dạy.
- Những gì chủ dạy thật (bấm 👍/👎, bảo bot im, dạy trong chat) vẫn giữ y nguyên.
- **Bot nhóm hết học sai là phải đáp lại lượt thả cảm xúc.** Trước kia chủ thả tim vào tin khách, hoặc một người thả liền hai cảm xúc, bị tính thành bot "bỏ lỡ" tin trước đó, làm bot nói ngày càng nhiều ở chính những nhóm mà nó im mới đúng.
- Chữ "up" trong câu bình thường như "up ảnh giúp em", và chữ "hỏi lại" trong một lời dặn dài, không còn bị hiểu thành khách hỏi lại do không ai trả lời.
- Nhãn do bot tự đoán từ tin của chủ không còn được tính nặng ngang lời chủ dạy trực tiếp.
- **Nhóm (Team) hết kẹt ở tài khoản đã cạn lượt.** Khi thẻ Claude Code, ChatGPT hoặc Grok Build có nhiều tài khoản, lượt của cộng sự trong nhóm nay chạy trên tài khoản còn hạn mức, như chat và việc nền. Trước kia nhóm lúc nào cũng chạy tài khoản 1, nên tài khoản 1 hết lượt tuần là cả nhóm báo "You've hit your weekly limit" dù tài khoản kia còn dư.
- **Hết lượt giữa lượt nhóm thì tự chạy lại bằng tài khoản kế.** Tài khoản báo hết lượt trước khi gọi công cụ nào: Naota cho nó nghỉ và chạy lại ngay, tin trả lời ghi rõ đang dùng tài khoản nào. Bước đã gọi công cụ thì không chạy lại, để không gửi hay đăng hai lần.
- **Câu báo hết lượt không còn bị đăng lên như câu trả lời của cộng sự.** Có lúc Claude Code in câu đó ra như câu trả lời bình thường, giờ nhóm nhận biết được và coi đó là lỗi hết lượt.
- **Workflow cũng biết đổi tài khoản.** Bước workflow chạy bằng Claude Code hoặc ChatGPT sẽ bắt đầu trên tài khoản còn lượt; nếu tài khoản hết lượt khi bước chưa làm gì, bước đó tự chạy lại bằng tài khoản tiếp theo và lần chạy cứ thế đi tiếp. Trước kia cả lần chạy dừng lại với câu "gói hết lượt" dù tài khoản kia còn dùng được.
- **Thẻ trên trang Models ghi đúng tài khoản đang chạy.** Dòng đầu của thẻ hiện tên, email và gói của tài khoản đang dùng. Trước kia thẻ lúc nào cũng ghi tài khoản 1, nên đang chạy tài khoản Max mà thẻ vẫn ghi "Pro".
- **Bước quy trình nay theo đúng mức suy luận của trợ lý.** Trước kia mức suy luận đặt cho trợ lý chỉ có hiệu lực khi chat và trong nhóm; bước quy trình, kể cả việc Kanban giao theo quy trình, lúc nào cũng chạy mức mặc định của model. Trợ lý chưa đặt mức thì bước vẫn chạy y như trước.
### Cải thiện
- **Câu trả lời dài chảy ra không còn khựng.** Trong lúc chữ đang về, Naota chỉ vẽ lại đoạn đang viết dở, các đoạn đã xong giữ nguyên. Đo với một câu trả lời 20.000 ký tự trên điện thoại yếu: thời gian vẽ từ 5,4 giây xuống 1 giây, hết hẳn các lần đứng hình.
- **Màn chính lúc rảnh nhẹ máy hơn.** Nền sao sau quả cầu vẽ thưa lại khi không ai nói và Naota không nghĩ, nhìn vẫn như cũ. Điện thoại đỡ nóng và đỡ hao pin khi để mở.

## [1.27.0] - 2026-11-11
### Thêm mới
- **Claude Agent SDK tự cập nhật.** Cùng công tắc "Tự cập nhật Claude Code mỗi ngày" ở trang Models nay giữ luôn gói Claude Agent SDK ở bản mới nhất trong dòng của nó. Naota chỉ lấy bản đã ra ít nhất ba ngày, chạy thử trước khi giữ, lỗi thì tự lùi về bản cũ. Bản mới dùng từ lần khởi động lại kế tiếp. Bản Docker vẫn nhận theo ảnh Naota mới.
### Sửa lỗi
- **Nối Google Ads không cần developer token nữa.** Ô đó nay không bắt buộc, và hướng dẫn đi theo lối Google Cloud: bật Google Ads API, xin mức Explorer ngay trong project, rồi tạo OAuth client. Người mới không còn mắc ở bước xin một token mà Google đã thôi đòi hỏi.
- **Ảnh trong chat hết tự biến thành ô trống sau 30 ngày.** Trước kia phiên đăng nhập hết hạn đúng 30 ngày tính từ lúc đăng nhập dù ngày nào cũng dùng; chat vẫn chạy nhưng ảnh và danh sách không tải được, cũng không có thông báo. Nay cứ còn dùng là phiên tự kéo dài.
- **Nếu phiên hết hạn giữa chừng, màn đăng nhập hiện ra ngay** chứ không để trang hỏng mà không ai hay.
### Cải thiện
- **Chat nhẹ đĩa hơn, và một kết nối hỏng không còn kéo chậm mọi lượt.** Mỗi lượt chat bớt hàng chục lần ép ghi đĩa (đỡ rõ trên VPS). Nguồn dữ liệu đứng hình hai lần liền thì Naota trả lời ngay bằng danh sách công cụ đang có và dò lại ở nền.
### Bảo mật
- **Ở mức Chỉ đọc, tool sửa nhãn của Google Ads không chạy được nữa.** Bản MCP mới của Google thêm tool tạo, sửa, xoá nhãn và tải video lên YouTube; hai tool về nhãn trước kia bị xếp nhầm sang nhóm đọc. Nay chúng chỉ chạy ở mức Toàn quyền, việc tạo asset ở mức Ghi nháp, và thẻ kết nối ghi rõ từng mức sửa được những gì.
- **Siết khung chat, trung tâm công cụ và việc chạy nền.** Chữ trong tin nhắn không còn chen được mã vào trang điều khiển. Trung tâm công cụ chỉ trả lời chính máy đang chạy Naota. Việc chạy ở mức Ghi nháp chỉ ghi được file thường trong bộ não.
- **Chatbot trả lời khách mà chưa tới mức Toàn quyền thì không giao việc cho AI chạy sau được nữa.** Nó vẫn tạo được lời nhắc chỉ nhắc bằng chữ. Muốn bot tự giao việc thì nâng bot lên Toàn quyền.
- **Bộ não nhập từ tệp vào lúc nào cũng ở trạng thái nghỉ.** Dù tệp viết thế nào, vòng lặp, plugin và nhắc việc đều bị tắt; cấu hình chạy lệnh của các engine cũng không được nhập vào. Thư viện đọc PDF được nâng lên bản đã vá lỗi.

## [1.25.6] - 2026-11-10
### Sửa lỗi
- **Ô Chi phí AI ở trang Văn phòng chỉ còn tính tiền thật.** Trước đây ô này cộng cả giá quy đổi của các lượt chạy bằng gói tháng (Claude Code, Grok), nên dùng gói Pro hay Max vẫn hiện vài chục đô dù không bị trừ thêm đồng nào. Giờ ô chỉ cộng tiền trả theo khoá API, lượt chạy bằng gói tháng vẫn được đếm nhưng tính 0 đô.

## [1.25.5] - 2026-11-10
### Sửa lỗi
- **Logo không còn vỡ khi mạng máy chủ chập chờn.** Trình duyệt trước chỉ giữ logo 1 phút, nên tải lại trang đúng lúc mạng rớt là màn khởi động và thanh bên hiện ảnh hỏng. Giờ logo được giữ lâu, đổi logo thì tự lấy ảnh mới.

## [1.25.4] - 2026-11-10
### Sửa lỗi
- **Mở hay tải lại trang nhanh trở lại, chừng 1 đến 2 giây.** Màn "Đang khởi động Naota..." từng đứng đủ 12 giây mỗi lần vì chờ dòng "Đang tải thêm..." ở cuối danh sách hội thoại, dòng này không bao giờ mất. Giờ màn khởi động bỏ qua dòng đó.

## [1.25.3] - 2026-11-10
### Sửa lỗi
- **Không còn chỗ nào hiện mã kiểu `page.chat.label` hay `app.pin_meta` thay cho chữ.** Chú thích khi rê chuột vào menu trái, nút trong cây file, dòng dưới file đang ghim ở ô chat từng kẹt ở mã vì được vẽ trước khi bộ chữ tải xong. Giờ bộ chữ tải xong là các chỗ đó tự đổi thành chữ.

## [1.25.2] - 2026-11-10
### Cải thiện
- **Số node và liên kết chuyển vào góc trên bên trái bản đồ bộ não**, rời thanh đầu trang cho gọn. Nút con mắt ẩn nó cùng nhãn thư mục.
- **Ô chọn bộ não ghi số node và liên kết trên một dòng**, không còn bị gãy làm hai.

## [1.25.1] - 2026-11-10
### Cải thiện
- Dọn dữ liệu mẫu trong bộ kiểm thử và từ điển phát âm.

## [1.25.0] - 2026-11-09
### Thêm mới
- **Mỗi hội thoại trong cột lịch sử có một nút ⋯** thay cho bốn icon rời (ghim, chuyển project, đổi tên, xoá). Menu có: Ghim lên đầu, Chuyển vào project, Đổi tên (sửa ngay tại dòng), Chia sẻ link, Xuất ra file .md, Đánh dấu chưa đọc, Lưu trữ và Xoá. Bấm chuột phải, hoặc nhấn giữ trên điện thoại, cũng mở menu này.
- **Lưu trữ hội thoại:** hội thoại lưu trữ rời khỏi danh sách nhưng giữ nguyên nội dung, Naota vẫn nhớ và ô tìm kiếm vẫn tìm thấy. Mục "Đã lưu trữ" ở đáy cột mở danh sách này. Nhắn tiếp vào hội thoại đã lưu trữ thì nó tự trở lại danh sách.
- **Chọn bộ não nào làm mặc định.** Trong bảng chọn bộ não, bấm ngôi sao ở một bộ não để đặt nó làm mặc định. Đổi xong thì bộ não mặc định cũ thành bộ não thường và xoá được (vẫn vào thùng rác 30 ngày).
- **Ô xoá bộ não nói rõ trước** bao nhiêu vòng lặp, nhắc việc sẽ dừng theo, và bot nào đang trả lời từ bộ não đó.
- **Bấm Kết nối GitHub, Naota kiểm tra máy có git chưa, thiếu thì tự cài** rồi mới mở bước đăng nhập. Cài không được thì hiện đúng lệnh để cài tay, nút Thử lại và nút Bỏ qua.
### Sửa lỗi
- **Giờ trong thông báo khớp múi giờ trong Cài đặt.** Trên VPS, cảnh báo bảo mật, thông báo hệ thống, giờ đồng bộ sao lưu và giờ sự kiện webhook từng in giờ máy chủ (UTC), lệch 7 tiếng.
- **Quy trình chạy bằng agent Claude dùng được mọi kết nối của Naota**, không còn báo "thiếu công cụ" khi cần Gmail, Sheet, Zalo hay MCP khác.
- **Trang Chatbot, mục Hội thoại chỉ hiện hội thoại của bộ não đang mở**, kể cả số đếm.
- **Git vừa cài xong được nhận ngay**, không phải khởi động lại Naota.
- **Nút cài app ở chân menu trái không còn tràn ra ngoài** trên máy tính bảng và laptop cảm ứng.
### Cải thiện
- **Đổi mật khẩu có thêm ô "Nhập lại mật khẩu mới"**, hai lần gõ phải khớp mới lưu.
- **Màn mạng nơ-ron và danh sách công cụ MCP không còn làm app khựng vài phút một lần.**
- **Xoá hội thoại hỏi lại ngay trong menu**, kèm gợi ý Lưu trữ nếu chỉ muốn cho gọn.
- **Không còn nút "Xem thêm":** kéo tới cuối danh sách là tự tải tiếp.
- **Dòng hội thoại gọn hơn:** tin ghim có dấu ghim nhỏ trước tiêu đề.

## [1.24.0] - 2026-11-09
### Cải thiện
- **Trang Tài khoản gọn gàng hơn.** Thanh tiêu đề trang được bỏ, hai tab Tài khoản và Bảo mật nằm ngay đầu trang.
- **Token API cho CLI chuyển sang trang Tích hợp** (nhóm Việc, trước là Webhook), tab Token API. Cả hai đều là cửa để chương trình khác gọi vào Naota nên giờ nằm chung một chỗ. Token đã tạo vẫn dùng như cũ.

## [1.23.0] - 2026-11-09
### Thêm mới
- **Trình sửa file tự lưu giống Google Docs.** Dừng gõ chừng một giây là file được lưu, nút Lưu hiện "Đang lưu…" rồi chuyển "Đã lưu". Dù đóng file, đổi sang file khác, tải lại hay lỡ vuốt lùi trang, chữ đã gõ vẫn còn.
- **Rớt mạng giữa chừng chữ vẫn còn.** Phần chưa kịp lưu được trình duyệt giữ lại và tự khôi phục khi mở file lần sau.
- **Trình sửa file .md và .txt có nút mic đọc chữ.** Bấm rồi nói, chữ hiện ngay chỗ con trỏ và được viết lại cho hợp ngữ cảnh, như mic ở khung chat.
- **Xuất và tải lên cả bộ não bằng một file .zip:** mỗi dòng trong hộp chọn bộ não có nút Xuất. File mang theo ghi chú, ảnh, agent, skill, workflow và bộ nhớ, không mang theo token, khoá, chat thô hay lịch sử git. Nút "Tải lên bộ não (.zip)" luôn tạo một bộ não mới, không đè bộ não đang có. Plugin, vòng lặp và nhắc việc đi kèm file đều được tắt sẵn, bật lại ở trang tương ứng nếu cần. Không có trần dung lượng cố định: máy chủ còn đủ chỗ trống là nhận, tới một triệu file. Nén và giải nén chạy nền có hiện tiến độ, file tải lên được gửi từng phần 32MB, nên bộ não lớn vẫn đi qua được Cloudflare Tunnel.
- **Đổi tên và xoá ngay trên từng dòng của hộp chọn bộ não**, cuối hộp có ba nút Tạo bộ não, Tải lên bộ não và Mở thư mục ngoài. Bốn nút rời cạnh hộp chọn trên thanh trên cùng đã gộp vào hộp này.
### Sửa lỗi
- **Khối chữ (như khối TEXT trong email nháp) tự xuống dòng** chứ không kéo dài sang bên phải. Khi đang sửa, vuốt ngang trên bàn di chuột không còn khiến trình duyệt lùi trang.
### Cải thiện
- **Màn hình khởi động:** mở Naota là thấy logo cùng dòng "Đang khởi động Naota…" cho tới khi trang đầu tiên đã có đủ dữ liệu. Naota vừa cập nhật hay khởi động lại thì màn này báo thêm lần mở đầu có thể lâu hơn một chút.
- **Mọi màn đang chờ tải dùng chung một kiểu hiệu ứng** giống trang Cộng sự: vòng xoay nhỏ với chữ "Đang tải", trang lớn thì vòng xoay nằm giữa. Trang đang nạp hết hiện nhầm câu "đang phát triển".
- **Số node và liên kết trên thanh trên cùng giờ chỉ có ở màn mạng nơ-ron**, nhờ vậy các trang khác gọn hơn.
- **Hộp chọn bộ não ghi số node và số liên kết cho từng bộ não**, khớp với số đồ thị đếm. Chỉ khi mở hộp mới đếm, nên trang tải không bị chậm.
- **Trang Cộng sự và Team hiện dòng "Đang tải…"** tại chỗ danh sách và cuộc trò chuyện chưa tải về, không để trống như đang bị treo.
- **Mở một team là thấy ngay tab Thông tin** ở khung bên phải trên màn rộng. Đóng khung đó thì lần sau Naota nhớ và để đóng.
- **Nút tìm kiếm, cài đặt và nút đóng của Team trông gọn đẹp hơn:** nút hình vuông, không có viền, cùng kiểu với các tab kế bên.
- **Danh sách team tải nhanh hơn chừng 2,5 lần**, và team có hàng chục nghìn tin nhắn vẫn mở nhanh như thường.

## [1.22.0] - 2026-11-09
### Cải thiện
- **App mở nhanh hơn thấy rõ.** Chừng 110 file giao diện lúc khởi động nay gom vào một gói chung. Với mạng có độ trễ 150ms, danh sách Cộng sự hiện ra sau khoảng 2 giây, thay vì gần 5 giây như trước.
- **Khởi động lại hay cập nhật xong không còn bị khựng ở lần mở đầu.** Bản nén gọn được lưu lại trên đĩa, chỉ file nào vừa đổi mới phải nén lại.
- **Trang Cộng sự không còn đứng chờ cả loạt.** Các lệnh đọc danh sách, trạng thái Cộng hưởng và việc nền chạy ở luồng phụ, không chặn các lệnh khác.
### Sửa lỗi
- **ChatGPT (Codex) không còn mất công cụ khi chat nghỉ vài phút rồi nhắn tiếp.** Lịch, Zalo, Drive dùng được ngay ở lượt sau.
- **Trên Windows, việc nền Codex mức "Được ghi" ghi được file trở lại.**
- **Sau lượt chat, ký ức hết bị hỏng hoặc mất thông tin.** Ký ức có dấu hai chấm trong mô tả vẫn giữ đúng loại, mô tả và thẻ. Ký ức đã hỏng trước đó tự lành lại khi sửa trong app.
- **Ollama Local làm được việc nhóm và việc nền.** Ollama ở máy nhà không đặt khoá cũng hết báo "engine chưa sẵn sàng".
- **Chạy sau Caddy (VPS Hostinger) thì nút Đăng nhập Facebook không còn bị khoá.**
- **Thẻ CapCut đăng nhập được.**
- **GitHub trong chat dùng đúng Lệnh kiểm tra đã lưu** và hiểu repo đặt app trong thư mục con.
- **Mở hội thoại ở trang Cộng sự hết báo nhầm "mở quá lâu".** Lúc trang đang tự kết nối lại thì không báo lỗi nữa. Mở Naota Core bị treo thì báo lỗi kèm nút Thử lại, và bấm Thử lại là tải lại thật.
- **Việc nền chạy bằng ChatGPT (Codex) mà bị chặn ghi file nay báo đúng là lỗi môi trường**, có kèm cách sửa, không còn nằm ở "chờ bạn trả lời".
- **Ký ức do việc nền ghi không còn bị gán nhầm nguồn** thành cuộc chat đang mở cùng lúc.

## [1.21.0] - 2026-11-09
### Thêm mới
- **Bot Zalo cá nhân hiện "đang soạn tin..." trong nhóm.** Dấu này chỉ bật khi bot đã quyết định trả lời (được gọi tên, hoặc bộ phán xử chọn lên tiếng) và giữ đến lúc gửi xong, nên nhóm không còn phải im chờ 20-30 giây mới thấy bot nói. Tin bot đọc mà không trả lời thì không hiện gì.
- **Ô bật tắt "Hiện đang soạn tin... trong nhóm khi bot sắp trả lời"** trong phần cài đặt từng bot ở trang Chatbot, mặc định bật.
### Sửa lỗi
- **Nút Nhập tin cũ của Zalo nhập được thật.** Trước đây cuộc chat nào đã có dù chỉ một tin trong Hộp thư đều bị bỏ qua, nên tài khoản đã bật Ghi hội thoại bấm nhập gần như không được gì. Giờ cuộc chat đã có tin nhận thêm các tin cũ hơn tin đầu tiên của nó, xếp lên trên đúng thứ tự thời gian.
- Tin cũ vừa nhập vào không nhảy xuống cuối khung chat đang mở, không khiến bot tưởng là tin mới, và nhóm vẫn chỉ giữ những tin gần nhất như trước.
- **"Đang soạn tin" ở chat riêng hết bị tắt cả giờ liền.** Trước kia chỉ cần một cuộc chat bị Zalo từ chối, hoặc MCP khởi động lại, là dấu này tắt ở mọi cuộc chat của nick trong suốt một giờ. Nay chỉ tắt riêng lượt đó, và dấu được giữ tới khi tin đã gửi đi.
### Cải thiện
- **Mở màn mạng nơ-ron không còn làm cả app đứng.** Bộ theo dõi file của đồ thị được dựng trên luồng riêng, nên bộ não nhiều thư mục không còn khiến mọi thao tác khác chờ tới 2 giây.
- **Mọi kết nối ra ngoài dùng chung một bộ chứng chỉ bảo mật**, nạp một lần lúc khởi động. Trước đây mỗi lần gọi ra ngoài (Telegram, Zalo, model...) đều nạp lại cả bộ, có lần làm app đứng gần 2 giây.
- **Đọc lịch sử Zalo cá nhân chạy nền.** Phần dò lại tin bị sót trong file lịch sử không còn chặn các thao tác khác.
## [1.20.1] - 2026-11-09
### Cải thiện
- Dọn tài liệu bên thứ ba.

## [1.20.0] - 2026-11-09
### Thêm mới
- **Khung trò chuyện hiện kế hoạch của bộ não như một danh sách việc.** Khi Claude Code, ChatGPT (Codex) hay Grok Build tự lập kế hoạch cho một việc nhiều bước, thẻ "Kế hoạch 2/5" hiện ngay trên câu trả lời: việc xong có dấu tích và gạch ngang, việc đang làm in đậm, việc còn lại để trống. Dòng trạng thái dưới khung chat ghi đang ở bước nào. Thẻ được giữ lại khi tải lại trang, và không tốn thêm token.
- **Bảy bộ não chạy bằng API key cũng có thẻ Kế hoạch.** OpenRouter, OpenAI, Anthropic API, Gemini, Groq, DeepSeek và Ollama có công cụ `naota_plan`: gặp việc từ 3 bước trở lên, model lập danh sách và đánh dấu từng mục khi xong. Tốn thêm khoảng 200 token mỗi lượt; muốn tắt thì vào menu **+** ở ô nhập, mục **Kế hoạch việc dài (bộ não API)**. Chỉ khung chat của chủ có công cụ này, bot trả lời khách và việc nền thì không.
- **Tab Công việc ở trang Cộng sự hiện việc cộng sự đang làm trong chat**: thẻ "Đang làm trong chat" kèm số bước và kế hoạch, xong lượt là thẻ tự tắt.
- **Tab Công việc hiện các lần chạy Quy trình mà cộng sự có tham gia.** Đang chạy thì ghi bước nào và của ai, chờ duyệt thì nằm ở Cần bạn, hỏng thì đánh dấu hỏng, bấm Mở là tới đúng quy trình. Bộ lọc nguồn có thêm "Quy trình".
- **Mỗi hội thoại ở cột trái có nhãn thư mục nhỏ ghi tên project.** Đang lọc đúng một project thì nhãn tự ẩn cho đỡ lặp.
- **Nhãn bộ não ghi tên dễ hiểu:** "Claude", "Codex", "Grok", "OpenRouter"... thay cho mã nội bộ như "cli".
### Cải thiện
- **Câu trả lời trải rộng hết khung chat**, không chừa khoảng trống lớn bên phải. Ở trang Cộng sự trên iPad câu trả lời rộng từ khoảng 780px lên hơn 1.000px; màn rất rộng thì dừng ở khoảng 120 chữ mỗi dòng cho đỡ mỏi mắt. Trang Trò chuyện và trang Team đổi theo cùng kiểu.
### Sửa lỗi
- **Chấm trạng thái trên thẻ cộng sự khớp với tab Công việc.** Việc đã bấm Xong hay đã xoá không còn làm chấm xanh hay chấm đỏ sáng lên.
- **Lần chạy Quy trình bị cắt giữa chừng** (máy chủ tắt khi đang chạy) không còn nằm mãi ở Đang làm.
- **Cài lại trợ lý từ Kho nay hiện lại ở trang Cộng sự.** Trước đây đổi tên hay sửa trợ lý của gói, gỡ rồi cài lại thì bị bỏ qua. Nay bản của bạn giữ nguyên, bản của gói được cài thêm dưới tên mới và màn hình nói rõ tên đó.
- **Xoá trợ lý, quy trình, kỹ năng của gói trong app thì Kho thôi báo "Đã cài"**, thẻ hiện lại nút Cài. Gỡ gói thì dọn sạch cả kỹ năng đang tắt và bản Claude Code đọc.

## [1.19.0] - 2026-11-09
### Bảo mật
- **Cần làm sau khi cập nhật:** mở Agent của từng chatbot, ghim các file bảng giá, chính sách, hướng dẫn mà bot cần đọc, rồi bấm **Thử** để chắc bot vẫn trả lời đúng. Bot chưa ghim file nào chỉ trả lời theo vai trò của Agent.
- **Chatbot chỉ đọc tài liệu ghim ở mục Tài liệu của Agent nó dùng**, cộng thư mục `rieng-theo-nhom/` và Google Docs gắn từ Agent. Trước đây bot coi mọi ghi chú trong bộ não là tài liệu, nên có thể trích ghi chú riêng của chủ cho khách.
- **Trang Tài khoản có tab Bảo mật mới.** Xem 2FA, các thiết bị đang đăng nhập (IP, trình duyệt, lần hoạt động gần nhất) và lịch sử đăng nhập đúng, sai, mọi lần đổi tài khoản. Có thể đăng xuất từng thiết bị hoặc tất cả thiết bị khác mà không phải đổi mật khẩu.
- **Báo ngay khi tài khoản có biến.** Đổi tên, đổi mật khẩu, bật tắt 2FA, đăng nhập từ mạng lạ: chuông và Telegram của chủ báo liền.
- **File cài đặt bị sửa từ ngoài NAOTA** thì mọi thiết bị bị đăng xuất và có cảnh báo đỏ. Lần đầu chạy bản này chỉ ghi nhận tài khoản hiện tại, không đăng xuất ai.
- **Trợ lý AI không còn đụng được file bí mật** (cài đặt, khoá mã hoá, phiên đăng nhập), ở mọi mức quyền.
- **Gỡ 2FA khi bị khoá:** thêm biến `NAOTA_RESET_2FA=1` rồi Redeploy. Mỗi giá trị chỉ dùng được một lần.
- **Hostinger: khi đã có tên miền HTTPS, cổng 7777 tự đóng với bên ngoài**, chỉ để lại đường vào có mã hoá.
- **Lỡ lộ link quản trị thì Google không đưa lên kết quả tìm kiếm.** Mọi trang của NAOTA giờ mang lệnh `noindex`, kể cả màn hình đăng nhập và link chia sẻ.
- **Bot AI không đọc được NAOTA.** GPTBot, ClaudeBot, PerplexityBot, công cụ SEO và máy quét như Shodan, Censys nhận lỗi 403. NAOTA cũng có `/robots.txt` cấm chúng.
- Trình duyệt thật, khung xem trước link khi dán vào Zalo hay Telegram, webhook Meta, Threads, Zalo OA, link chia sẻ `/s/` và Naota Gate vẫn chạy như cũ. Cần tắt lớp chặn thì đặt `NAOTA_BLOCK_BOTS=0`.
- **Các file bảo mật tài khoản không còn lọt vào git hay image Docker** khi chạy `git add -A` hay `docker build` trên máy.
### Sửa lỗi
- **Chatbot tra tài liệu, lượt học tự động và nhắc việc không còn làm cả app đứng vài giây.** Các việc này giờ chạy ở luồng phụ và không còn quét cả bộ não.
- **Trang Cộng sự hết phải chờ khoá dữ liệu Cộng hưởng**, và danh mục kết nối thôi kiểm tra lại ổ đĩa mỗi lần gọi.

## [1.18.0] - 2026-11-09
### Sửa lỗi
- **Tin việc hỏng cần bạn xử lý nay là tin khẩn.** Trước đây nó ở mức "đáng chú ý", mà bộ lọc thông báo mặc định chỉ cho tin khẩn đi Telegram, nên trên máy mới việc hỏng không bao giờ tới điện thoại. Muốn bớt thì vẫn tắt được nhóm Sự cố trong Thông báo.
- **Việc hỏng nay luôn báo về Telegram của chủ.** Việc giao từ khung chat trên web mà hỏng cần bạn xử lý, trước chỉ báo vào đúng khung chat đó; nay gửi thêm một tin vào Telegram của bạn để bạn biết khi không mở máy.
- **Việc nhóm (Team) bị chặn, hỏng hay chờ bạn duyệt** trước chỉ nằm trong chuông; nay cũng gửi về Telegram của bạn.
### Cải thiện
- **Văn phòng 3D hết chữ đè nhau.** Tên mỗi bàn nằm gọn trên đúng bàn đó, không rộng quá bàn, tên dài thì xuống hai dòng. Hai nhãn chạm nhau trên màn hình thì giữ nhãn quan trọng hơn (tên phòng, việc đang chạy, việc hỏng), nhãn kia tạm ẩn và hiện lại khi phóng to.
- Mục **Cần bạn xử lý** trên trang Văn phòng ghi rõ tin việc hỏng có đang tới Telegram không. Chưa nối Telegram thì nói thẳng là tin chỉ nằm trong chuông, kèm nút mở Cài đặt.

## [1.17.0] - 2026-11-09
### Thêm mới
- **Phòng họp trong Văn phòng 3D**: khi trưởng nhóm Team đang chia việc hay tổng hợp, cả nhóm đứng dậy đi vào phòng họp ngồi quanh bàn, xong thì tự về bàn mình.
- **Bong bóng trao đổi** trên đầu trợ lý đang nói trong Team: đang chia việc, đang trả lời nhóm, đang làm việc nhóm, đang giúp.
- **Dòng tin chạy** dưới cảnh 3D: ai vừa giao gì cho ai, việc nào vừa chạy đạt hay hỏng, mới nhất trước.
- **Chi phí AI trong ngày** thêm vào hàng số đầu trang, kèm số lượt gọi AI. Tính cho cả máy chủ; engine chạy bằng gói thuê bao tính 0.
- **Biển mỗi phòng ban** ghi thêm số trợ lý, số lượt chạy và số lượt hỏng trong ngày. Mỗi phòng có **tường kính** ba mặt, mặt trước để mở cho dễ nhìn.

## [1.16.0] - 2026-11-09
### Thêm mới
- **Văn phòng: thấy trợ lý giao việc cho nhau.** Mục mới **Giao việc trong ngày** ghi ai giao việc gì cho ai, lúc mấy giờ, đang làm, xong hay hỏng. Lấy từ trưởng nhóm Team giao cho thành viên, thành viên nhờ nhau, thẻ trên Bảng việc giao cho trợ lý, và các bước nối nhau của Quy trình.
- **Trong 3D**, mỗi lần giao việc là một tờ giấy bay theo vệt đứt nét từ bàn người giao sang bàn người nhận, kèm tên việc; người nhận gõ phím ngay. Việc anh tự giao đi ra từ nhân vật **Bạn** ở mép trước văn phòng. **Phát lại ngày này** cũng phát cả các lần giao việc theo đúng giờ.
- Trợ lý đang làm một bước của Team hay một thẻ việc thì bàn sáng đèn và hiện trong dải **Đang chạy ngay lúc này**. Có việc mới được giao thì trang tải lại ngay.

## [1.15.0] - 2026-11-09
### Thêm mới
- **Văn phòng 3D**: bấm **Xem 3D** trên trang Văn phòng. Mỗi phòng ban một khu, mỗi trợ lý và mỗi việc tự chạy một bàn, đèn trên bàn đúng trạng thái thật.
- **Chạm vào bàn** để xem việc đó: số lượt đạt, lần chạy cuối, lý do dừng và việc nên làm.
- **Đang chạy ngay lúc này**: dải trên cùng trang Văn phòng cho biết việc nào đang chạy ở giây này (vòng lặp, lịch hẹn, việc trên bảng, lệnh chạy nền), chạy từ mấy giờ, đã bao lâu. Hỏi lại hệ thống mỗi 5 giây, đồng hồ đếm từng giây.
- Trong 3D, bàn đang chạy bật **đèn xanh dương**, có nhãn **Đang chạy** và nhân vật gõ phím liên tục; chạy xong là đèn về đúng kết quả và chữ Đạt hoặc Lỗi hiện ngay.
- **Phát lại một ngày**: chọn ngày rồi bấm **Phát lại ngày này**, từng lượt chạy hiện lần lượt theo giờ, chữ Đạt hoặc Lỗi bay lên trên bàn.
- Nhân vật chỉ cử động khi nhật ký có lượt chạy mới. Phần 3D chỉ tải khi bấm nút, máy không vẽ được 3D thì vẫn xem dạng thẻ như cũ.

## [1.14.0] - 2026-11-09
### Thêm mới
- **Trang Văn phòng** (thanh bên, ngay dưới Việc cần làm): mỗi phòng ban một thẻ, đèn xanh là chạy đúng, đỏ nhấp nháy là hỏng hoặc tự tạm dừng, xám là chưa có ai.
- **Mục Cần bạn xử lý**: việc nào tự dừng, lỗi, trễ lịch, chưa đạt chỉ tiêu hay đang chờ duyệt, kèm lý do và việc nên làm.
- **Số liệu thật từ nhật ký**: lượt chạy, lượt hỏng theo giờ của bạn, cập nhật 30 giây một lần; chọn ngày cũ để xem lại.
- **Chỉ tiêu mỗi ngày** đặt trong `Naota/office.json`. Trang chỉ đọc, che token và đường dẫn máy chủ.

## [1.13.1] - 2026-11-08
### Sửa lỗi
- **Tin Zalo đến lúc mạng chập chờn vài giây** nay vào Hộp thư, không chỉ nằm trong lịch sử chat.
- **Một tin Zalo xử lý lỗi** không còn kéo mất các tin đến cùng lượt với nó.
- **Lỗi kết nối Zalo được ghi vào nhật ký** thay vì bị bỏ qua, nên tin bị mất vẫn để lại dấu vết.

## [1.13.0] - 2026-11-08
### Thêm mới
- **Gói ChatGPT nghe được giọng anh**, không tốn thêm tiền ngoài gói. Tai nghe tự theo mô hình đang dùng, không cần cài.
- **Zalo OA kết nối bằng đăng nhập OAuth v4** của Zalo, không phải dán refresh token.
- **Chấp nhận hoặc trả lại một việc** không qua bước tự kiểm, ngay trong chat.
### Cải thiện
- **Review chéo GitHub do anh bật**, mặc định tắt, chạy bằng mô hình của chính chat đó hoặc mô hình chọn trên từng thẻ.
- **Việc không qua bước tự kiểm** được trả về cho người làm sửa, không hỏi anh một câu hỏi rỗng.
- **Đọc chính tả vẫn chạy** khi chuyển tab hoặc chuyển app.
### Sửa lỗi
- **Sau khi cập nhật, trang vẫn ở bộ não của anh**, Nhóm không còn biến mất.
- **Ô chat trang Cộng sự** không còn bị khoá sau khi cập nhật.

## [1.12.0] - 2026-11-08
### Thêm mới
- **Chat của kênh quản trị** hiện trong lịch sử của Naota Core và của agent được nối, kể cả bot Zalo của anh.
- **Thẻ agent hiện tag** ngay dòng dưới tên, cạnh avatar.
### Cải thiện
- **Mở chat và mở trang tức thì** từ bản trình duyệt đã thấy trước đó, rồi cập nhật lại khi máy chủ trả lời.
- **Mở app, đổi trang, đổi chat** chỉ cần một lượt hỏi máy chủ cho mọi thứ cần đọc.
- **Lượt chat, việc Kanban và trang đọc nặng** không còn làm chậm các cú bấm khác.
- **Đọc to** chọn giọng tiếng Anh hay tiếng Việt theo ngôn ngữ của câu trả lời.
### Sửa lỗi
- **App trên iPhone (iOS 26, 27)** không còn dải mờ ở đầu màn hình. Icon đã thêm từ trước phải gỡ ra thêm lại mới hết.
- **Chatbot của khách im lặng** khi gói Claude chạm trần chi tiêu tháng, không gửi câu lỗi tiếng Anh cho khách.

## [1.11.0] - 2026-11-08
### Thêm mới
- **Đặt tên từng tài khoản** ngay lần đăng nhập đầu và đổi tên được sau đó, để hai tài khoản không bao giờ trông giống nhau.
- **Tải ảnh riêng làm avatar** và dùng ảnh đó làm icon trên tab trình duyệt, mở nhiều NAOTA cạnh nhau vẫn phân biệt được.
- **Gửi chat qua API không cần chờ** (`POST /chat/jobs`): gửi việc rồi quay lại lấy kết quả sau.
### Cải thiện
- **Danh sách nhà cung cấp trên trang Models** mở ngay tại chỗ, không bật bảng riêng.
- **Vai trò của trợ lý** nằm trong nút (i) cạnh tên, không còn dòng chữ xám bị cắt giữa chừng.
- **Trang Nhóm** gập phần giải thích và mô tả nhóm vào nút (i).
- **Cuộc gọi với cộng sự** giữ đủ hướng dẫn dài và luật đã ghim.
- **Bỏ trần thời gian** của Grok, Claude Code, ChatGPT, việc nền và Nhóm: việc dài chạy tới cùng, vẫn có nút Dừng.
- **Trang và chuyển chat không còn khựng** khi việc nền đang ghi dữ liệu.
### Sửa lỗi
- **Tin Zalo riêng bị sót** được lấy bù từ lịch sử, chỉ khi lịch sử thật sự có tin mới.
- **Tin thoại Zalo** lại nghe được qua Groq và OpenAI.
- **Antigravity** không còn dừng ở phút thứ 15.
- **Chat chuyển sang tài khoản Claude thứ hai** không còn chết với lỗi "ProcessError exit code 1".
- **PR đã gộp** không còn để biểu tượng "đang chờ kiểm" trong chat.

## [1.10.0] - 2026-11-08
### Thêm mới
- **Gợi ý tin nhắn kế tiếp** hiện mờ trong ô chat trống, bấm Tab là điền vào.
- **Chấm đỏ chưa đọc** trên mọi danh sách lịch sử chat, tắt khi anh mở chat đó.
- **Chọn giọng ChatGPT Live riêng** cho từng cộng sự.
- **Tắt việc hẹn giờ trên một máy**, để hai máy chạy cùng bộ não không làm trùng việc.
### Cải thiện
- **Cuộc gọi với cộng sự** tự giới thiệu đúng tên cộng sự đó, không xưng là trợ lý chính.
- **Agent trong quy trình** chưa chọn mô hình riêng thì chạy bằng mô hình chính, không tự rơi về Claude.
- **Trang Chatbot** mở nhanh hơn khi hòm thư có nhiều hội thoại.
### Sửa lỗi
- **Chat không còn kẹt "Mất kết nối tới máy chủ"** chỉ vì một tin lỗi hoặc phiên đăng nhập đã hết hạn.

## [1.9.0] - 2026-11-07
### Thêm mới
- **Trang Link chia sẻ làm lại:** đổi được địa chỉ sau `/s/`, đếm lượt xem từng link, tìm, lọc, sắp xếp và phân trang.
- **Mã QR** cho mọi link chia sẻ.
- **Cloudflare là kết nối dựng sẵn**, nằm cạnh GitHub, vào bằng token hoặc đăng nhập web.
- **Mỗi ngày một việc ưu tiên** gắn sao.
- **Âm thanh khi tick việc**, có nút bật tắt cạnh nút sáng tối.
- **Thói quen lỡ hẹn** có thêm nút Bỏ qua và Xoá.
- **Mọi thứ trong Của tôi đều lên thông báo**, không chỉ một phần như trước.
### Cải thiện
- **Đọc chính tả viết lại câu:** chữ hiện ngay trong ô chat, nói xong mô hình viết lại đúng ngữ cảnh rồi mới gửi. Lỗi thì giữ nguyên câu đã nghe.
- **Mic nghe đúng tên AI** như Groq, Claude, Gemini, không còn đẩy từ của anh ra xa.
- **Đẩy mã GitHub lỗi tự thử lại**, và chạy tiếp ngay khi GitHub được nối lại.
- **Gộp mã GitHub vẫn chạy** khi đóng bảng hoặc đóng tab.
- **Danh sách repo GitHub** theo kiểu trang Việc cần làm.
- **Ô mô hình trong chat** hiện đúng mô hình đang trả lời khi phải chuyển sang thẻ dự phòng.
### Sửa lỗi
- **Không mất tin nhắn** khi vừa gửi đã chuyển app trên điện thoại: tin được giữ tới khi máy chủ nhận.
- **ChatGPT Live hết lượt** tự chuyển sang tài khoản hoặc đường gọi khác, không kẹt trên gói đã hết.
- **Android** không còn mất chữ hay lặp chữ khi đọc chính tả.
- **Đẩy GitHub từ chat** không còn kẹt vì việc kiểm của hệ điều hành khác.
- **Biểu tượng GitHub trong chat** không còn đứng màu cam sau khi đã gộp xong.
- **Review chéo GitHub** không còn chọn gói không chạy được việc đó.
- **iPhone:** menu không còn đè ô chọn ngôn ngữ, app thêm vào màn hình chính bấm lại đúng chỗ.
- **Nút + trang Việc cần làm** trên điện thoại không còn che dòng cuối.
- **Không còn bong bóng trả lời rỗng** khi quay lại một chat đang chạy.

## [1.8.1] - 2026-11-07
### Sửa lỗi
- **Nick Zalo rớt đăng nhập thì chuông báo ngay:** trước đây bot im mà chủ không hay biết, vì lỗi chỉ nằm trong nhật ký máy chủ. Nay chuông và Telegram báo rõ nick nào cần đăng nhập lại, và thẻ bot nói đúng lý do.

## [1.8.0] - 2026-11-05
### Bảo mật
- **Đóng nhiều đường rò từ đợt rà soát:** chatbot và việc nền dưới mức Toàn quyền không còn ghi được vào chỗ chứa mã chạy, việc hẹn giờ không vượt mức quyền của người tạo, file HTML mở từ bộ não chạy trong hộp cách ly, trang lạ trên máy không gửi lệnh vào NAOTA được.
### Thêm mới
- **Trang Models mới:** nút Ngắt kết nối trên mọi thẻ, OpenAI Compatible và Claude Compatible thêm được nhiều key và tự chuyển key khi hết lượt, Antigravity trên VPS thêm được tài khoản (phần này chưa thử với `agy` thật).
- **Naota Core sửa như một trợ lý**, đổi được tên riêng theo từng bộ não. **Một bot phục vụ tới 100 Trang Facebook.** Avatar có menu tự sắp xếp, gọi thoại từ chat trợ lý thì nói đúng vai trợ lý đó.
### Cải thiện
- **Việc nền bằng API key chạy tới cùng**, tới 500 vòng công cụ, mức Toàn quyền có terminal thật. **Chat sửa được mọi việc và lịch hẹn** trong Việc cần làm.
- **Nhanh và gọn hơn:** chuyển chat, Việc cần làm, Nhóm và Trợ lý tức thì, mic chép lời có ở hộp trả lời khách, Enter là gửi, trên Android không còn lặp từ.

## [1.7.0] - 2026-11-05
### Thêm mới
- **Việc của tôi có Nhịp hôm nay**: chuỗi Ngày sạch, gắn sao tối đa 3 việc ưu tiên, Bỏ qua lần này cho việc lặp, icon Dời và Xoá ngay trên dòng (xoá nhầm thì bấm Hoàn tác), và lời khen khi xong việc.
- **Lượt trả lời dài xong thì báo điện thoại**: từ 3 phút trở lên chuông sẽ rung, máy đang mở thì thôi. Lệnh chạy ngầm xong tự báo về đúng khung chat rồi làm tiếp phần đã hẹn.
### Cải thiện
- **Việc hẹn giờ tạo trong chat Cộng sự** báo về đúng chat đó và chạy đúng vai trợ lý đó, sự cố cũng báo về nơi giao việc. Việc đã tạo trước đây vẫn chạy như cũ. Lịch chạy bằng Codex giờ giao được việc cho Nhóm.
- **Hộp thư mở hội thoại tức thì**, chỉ tải phần tin mới. **Tên gói Claude hiển thị đúng** theo nhà cung cấp (ví dụ Ultra).

## [1.6.1] - 2026-11-04
### Thêm mới
- **Nút Sửa Agent ngay trong form Chatbot**: sửa Agent của bot tại chỗ, phần đang nhập trong form vẫn còn nguyên.
### Sửa lỗi
- **Luật dạy Trợ lý trong chat giờ tới được bot**: bot ở mọi mức quyền đều làm theo, không cần chép lại vào file Agent.
- **Bot đọc được danh thiếp Zalo**: khách gửi danh thiếp thì bot và Hộp thư thấy tên và số điện thoại.
- **Bot mức Chỉ đọc, Đọc tài liệu, Được ghi biết giờ hiện tại**: khách hỏi hôm nay hay giờ làm việc, bot không còn phải đoán.

## [1.6.0] - 2026-11-04
### Thêm mới
- **Threads vào thẻ Kết nối Meta**: bình luận dưới bài Threads về Hộp thư, bot trả lời công khai được. Mỗi tài khoản chọn tắt, chỉ hiện Hộp thư, hoặc bot trả lời. Threads chỉ cho ẩn bình luận chứ không cho xoá, NAOTA nói rõ và hỏi lại trước khi làm.
- **Nhóm làm được nhiều hơn**: gắn repo GitHub (sửa trên nhánh riêng, mở PR, CI đỏ tự giao sửa tối đa 3 vòng), gọi `/skill` trong chat Nhóm, và thành viên tự mở việc khi được giao từ khung chat, mặc định tối đa 5 việc mỗi ngày.
- **Việc của tôi có Tags và việc con**: Dự án cũ tự thành tag, không mất gì. Ghi chú gắn được link, `[[note]]` và file.
- **Kênh API nội bộ (thử nghiệm)**: một máy chủ của bạn hỏi Chatbot qua HTTP. Khoá hiện một lần, bot chỉ đọc, mặc định chỉ chính máy chạy NAOTA gọi được.

### Cải thiện
- **Kéo thả sắp xếp** Project, chat đã ghim và tag, mọi máy thấy cùng thứ tự. Thẻ Naota Core nói rõ đang chạy model nào và chọn được ngay trên thẻ. Điện thoại có nút **Cài lên điện thoại** trong menu.
- **Claude Code chờ việc chạy nền xong** rồi trả lời tiếp, tối đa 30 phút. Câu trả lời cho tin nhắn thêm giữa chừng hiện ngay dưới tin đó. Antigravity hết báo nhầm là không đọc được file ngữ cảnh.

## [1.5.0] - 2026-11-04
### Thêm mới
- **Nhắn riêng cho người bình luận** ngay trong hội thoại bình luận: chọn Trả lời công khai hoặc Nhắn riêng phía trên ô soạn. Meta cho một lần mỗi bình luận, trong vòng 7 ngày.
- **Instagram vào chung Hộp thư**: tick "Nối cả Instagram của Trang" khi kết nối, tin nhắn và bình luận Instagram về cùng chỗ, cùng bot với Trang.
- **Menu "..." của mỗi hội thoại** có thêm Xem trang cá nhân, Chặn, Xoá hội thoại. NAOTA luôn hỏi lại trước khi Xoá, vì xoá bình luận hay hội thoại Zalo cá nhân là xoá thật trên đó.

### Cải thiện
- Thẻ Facebook Messenger đổi thành **Kết nối Meta**, có icon từng ứng dụng, thêm nút **Gỡ kết nối** từng Fanpage. Hội thoại cũ vẫn giữ. Bình luận và Instagram có icon riêng để dễ phân biệt trong Hộp thư.

## [1.4.0] - 2026-11-03
### Thêm mới
- **Chọn múi giờ** ở **Cài đặt** (khối Ngôn ngữ và múi giờ) và ở bước cuối bộ cài lần đầu. "Hôm nay, hôm qua", nhắc hẹn và số liệu báo cáo tính theo múi giờ đó, kể cả khi máy chủ chạy giờ UTC. Mặc định là giờ Việt Nam.

### Sửa lỗi
- **Hết đơ máy lúc NAOTA đang trả lời**, và hết cảnh "Đang kết nối lại" lặp đi lặp lại trên máy hay mạng chậm.
- **Máy chủ nhỏ (VPS 1-2 nhân) không còn đứng hình** vì vài việc chậm chạy chặn cả app. Bộ nghe tin thoại chừa lại một nhân cho máy chủ.
- **Báo hết hạn mức 5 giờ của gói Claude ghi giờ mở lại theo múi giờ của bạn**, không còn theo giờ UTC.
- Windows: kết nối chạy bằng `npx` không còn hỏng khi đường dẫn có dấu cách, và link dạng `/C:/...` trong câu trả lời bấm mở được.

### Cải thiện
- **Mở chat mới bằng Claude Code đỡ tốn hạn mức**: phần lời dặn hệ thống giữ y nguyên giữa các chat để đọc lại từ bộ nhớ đệm.
- Bảng từ 4 cột trở lên trong Trò chuyện được rộng hơn trên máy tính, chữ thường vẫn giữ khổ dễ đọc.

## [1.3.6] - 2026-11-03
### Sửa lỗi
- **Trên điện thoại, bấm nút Cập nhật ở đáy menu thì menu tự đóng**, trang Cập nhật hiện ra ngay. Trước đây trang đã chuyển nhưng menu vẫn che.
- **Bấm Nâng cao trên điện thoại không còn làm menu đóng mất**, nên chọn được các mục bên trong.

## [1.3.4] - 2026-11-03
### Sửa lỗi
- **Bot Zalo trong nhóm nhận ra khi được tag bằng tên Zalo của nick**, kể cả ngay sau khi máy chủ khởi động lại. Trước đây NAOTA quên tên đó mỗi lần khởi động lại, nên tag nick bằng tên khác với tên kết nối thì bot im.

## [1.3.3] - 2026-11-03
### Sửa lỗi
- **Trang Chatbot ghi đúng tên bộ não đang chọn**, không còn hiện chữ "brain" hay đường dẫn thư mục. Phần giải thích mức **Được ghi** và **Toàn quyền** của bot cũng ghi "bộ não".

## [1.3.2] - 2026-11-03
### Cải thiện
- **Tiêu đề trang khớp tên trên thanh bên**: Bản đồ bộ não, Việc cần làm, Trợ lý, Kết nối dữ liệu, Kênh của tôi, Chọn Models.
- **Trên điện thoại, ô chọn bộ não nằm đầu menu**, mở menu ra là thấy ngay đang ở bộ não nào.

## [1.3.1] - 2026-11-03
### Cải thiện
- Chỉ đổi số phiên bản. Hai thay đổi định đưa vào bản này nằm ở bản 1.3.2.

## [1.3.0] - 2026-11-03
### Cải thiện
- **Thanh bên mới một cột**: các mục chia khúc có tên nhỏ (Đội ngũ, Kiến thức, Kết nối, Hệ thống).
- **Tên mục dễ hiểu hơn trên thanh bên**: Bản đồ bộ não, Trò chuyện, Việc cần làm, Trợ lý, Kết nối dữ liệu, Chọn Models.
- **Số phiên bản và nút Cập nhật luôn hiện dưới đáy thanh bên**, có bản mới thì nút chuyển vàng.
- **Nâng cao nằm dưới Tài khoản**, bấm là xổ Terminal, Plugin, Webhook, Phiên đăng nhập, Link chia sẻ và Cộng đồng NAOTA. Ngôn ngữ chọn trong Cài đặt. Các trang và thanh trên giữ nguyên như 1.2.1.

## [1.2.1] - 2026-11-03
### Cải thiện
- **Chợ ứng dụng có Naota Gate**: ChatGPT, Claude nối vào Naota qua một gói, đọc và nhắn vào hội thoại, ghi sổ tay. Máy đã cài gói **Naota trong ChatGPT** thấy Gate như một bản cập nhật, không phải nối lại.
- **14 gói của Chợ ứng dụng đổi sang mã tiếng Anh**, ví dụ Quản lý khách hàng là `naota.crm`. Gói đã cài hiện **Có bản mới** và cập nhật tại chỗ, giữ nguyên dữ liệu.

## [1.2.0] - 2026-11-03
### Thêm mới
- **ChatGPT, Claude ghi sổ tay vào Naota.** Khi bạn bàn việc với một AI bên ngoài đã nối vào Naota, AI đó ghi lại bạn đã nói gì, đã chốt gì và vì sao. Naota giữ được ngữ cảnh và nhớ quyết định của bạn, không tốn lượt chạy nào.
### Cải thiện
- Trang **Ghi nhớ** ghi rõ là **NAOTA**: đồng bộ NAOTA với GitHub, NAOTA tự học từ trò chuyện, NAOTA đã tự học gì.

## [1.1.1] - 2026-11-03
### Sửa lỗi
- **Menu trên điện thoại không còn đè chữ.** Các mục cuối (Nguồn dữ liệu, Chợ ứng dụng, Hệ thống...) từng tràn lên ô ngôn ngữ, ô chọn bộ não và số phiên bản. Giờ mọi thứ xếp liền nhau, vuốt xuống là thấy.

## [1.1.0] - 2026-11-02
### Thêm mới
- **Bộ cài cho máy tính.** Tải Naota-Setup.exe (Windows) hoặc Naota-macOS.dmg (Mac), mở như mọi ứng dụng, không phải gõ lệnh.
- **Fanpage nối một lần, dùng cho ba việc:** bấm Đăng nhập Facebook là bot trả lời tin nhắn Messenger, trả lời bình luận dưới bài, và Naota đăng bài lên Trang ngay hoặc theo lịch. Có hướng dẫn từng bước.
- **Nghe tin nhắn thoại không cần Groq:** dùng khoá OpenAI, Gemini, hoặc bộ nghe chạy ngay trên máy. Chatbot Zalo cá nhân nghe được tin thoại và xem được video khách gửi.
- **AI bên ngoài giao việc cho Naota:** tìm, đọc và gửi lời nhắn vào một cuộc trò chuyện của Naota như chính bạn gõ, bạn xem được trực tiếp và bấm Dừng khi cần.
### Cải thiện
- **Chữ hiện ra dần khi trả lời** với mọi bộ não: Claude Code, Grok Build, Antigravity và các bộ não dùng khoá API.
- **Trang Webhook làm lại:** tóm tắt gọn một dòng, mỗi webhook mở trong một cửa sổ riêng, tìm quy trình theo tên.
- **Chọn bộ não** bằng danh sách riêng của Naota, giống nhau trên mọi máy và tự sắp được thứ tự. File .html mở ra xem trang ngay, mã ở tab bên cạnh. Dán đoạn dài thì xem trước rồi chọn dán hay đính kèm.
- **Đội ngũ tự thử lại** bước gặp lỗi tạm thời, và mỗi phần của kế hoạch ghi rõ phải chờ phần nào xong trước.
### Sửa lỗi
- Đăng nhập Claude trên máy có trình duyệt tự hoàn tất, không còn chờ mã. Kéo thả file vào khung chat chính chạy lại, ghi nhớ bớt lấy nhầm nhật ký cũ, tên file có dấu giữ đúng khi tải về.
## [1.0.5] - 2026-11-02
### Sửa lỗi
- **Nút Cập nhật trên VPS không còn đứng chờ mãi.** Máy chủ chạy NAOTA bằng tài khoản thường mà chưa cho phép tự cập nhật thì trang báo lỗi ngay, kèm lệnh cập nhật tay và cách bật nút Cập nhật, thay vì chờ 10 phút rồi bảo tải lại trang.

## [1.0.4] - 2026-11-02
### Cải thiện
- **Bộ icon mới** cho cả thanh bên lẫn bên trong app, nét gọn và dễ nhận hơn.
- Mục **Linh vật** đổi tên thành **Avatar**.
- **Cập nhật** ra hẳn thanh bên, ngay dưới **Tài khoản**. Có bản mới thì mục này hiện chấm **Mới**.
- Chữ "brain" sót lại trong giao diện, trang Plugin và trang Tự học đã đổi sang tiếng Việt: **bộ não** là kho ghi chú, **model AI** là Claude, ChatGPT...

## [1.0.3] - 2026-11-02
### Cải thiện
- **Trang Tài khoản và Cài đặt** ghi khối **Tên NAOTA** thay cho chữ Workspace. Trang **Models AI** ghi nhãn **Chính** trên thẻ bộ não chính.

## [1.0.2] - 2026-11-02
### Cải thiện
- **Chợ ứng dụng gọi một tên.** Nút và lời nhắc ở trang Cộng sự, Nguồn dữ liệu, Plugin đều ghi **Chợ ứng dụng**, khớp thanh bên.
- **Bớt chữ tiếng Anh khó hiểu:** trang Học ghi Ghi nhớ, Cộng sự, Quy trình, Bảng việc, **Dọn dẹp định kỳ**; trang Models AI ghi **bộ não chính**; trang Tài khoản ghi **Tên NAOTA của bạn**.

## [1.0.1] - 2026-11-02
### Cải thiện
- **Thanh bên gọn hơn.** Mọi mục hiện một lượt, không phải mở từng nhóm. Mục ít dùng gom vào nhóm **Nâng cao**, nhóm **Hệ thống** ghim ở đáy.
- **Tên menu dễ hiểu hơn:** Sơ đồ, Tài liệu, Ghi nhớ, Đội ngũ, Bảng việc, Nguồn dữ liệu, Chợ ứng dụng, Kênh của tôi, Models AI. Ra lệnh bằng giọng nói nhận cả tên mới.
- **Màn chào mừng nói dễ hiểu hơn.** Chọn bộ não bằng gói bạn đang dùng, vào xong bấm **Đăng nhập Claude** ở **Models AI**, không phải gõ lệnh.
- **Trang chủ toàn tiếng Việt:** Bộ não, Cộng sự, Kỹ năng, Quy trình, số ghi chú.
## [1.0.0] - 2026-10-31
### Thêm mới
- **NAOTA ra đời.** Bộ não AI của riêng bạn, do Hoàng Ngọc Vương phát triển cho cộng đồng NAOTA.
