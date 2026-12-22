# Chatbot (Bot chuyên trách)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/25-chatbots.md)*

Trang này giúp bạn cho một **Agent** đã tạo ra tiếp người ngoài. Người ta nhắn vào một bot riêng trên **Telegram** hoặc **Zalo**. Agent trả lời đúng theo quy định bạn viết cho nó. Gặp câu quá tầm thì chuyển cho người thật.

Hợp với mọi việc bạn phải trả lời đi trả lời lại: hỏi đáp về sản phẩm hay dịch vụ, giải thích quy định nội bộ cho đồng nghiệp, trực câu hỏi của học viên, chỉ dẫn thành viên trong cộng đồng, lọc câu hỏi trước khi tới tay bạn.

Điểm khác cốt lõi so với [Kênh Telegram](11-telegram.md):

- Bot Telegram ở trang **Kênh Admin** chính là **Naota của bạn**. Nó có toàn quyền, đọc brain chính, gọi được mọi nguồn dữ liệu, và chỉ bạn nhắn được.
- Bot ở trang **Chatbot** là **một Agent ngồi trực**. Mặc định nó chỉ đọc, chỉ thấy brain của riêng nó, và người lạ nhắn được.

Hai thứ này không thay cho nhau được.

Bot chuyên trách **làm được việc thật** khi bạn nâng mức quyền: ghi file, gọi nguồn dữ liệu, thậm chí thao tác ra bên ngoài. Có điều người cầm lái là người đang nhắn cho bot, không phải bạn. Vì vậy hãy đọc kỹ mục [Bốn mức quyền](#bốn-mức-quyền---bot-được-làm-gì) trước khi nâng.

## Tóm tắt tính năng

- Một bot gồm một **Agent** trong một brain, cộng một **token riêng** trên Telegram hoặc Zalo. Bot đọc tài liệu của chính brain đó.
- **Kênh do bạn chọn**: Telegram hoặc Zalo. Khách Việt Nam thì gần như lúc nào cũng nên chọn Zalo, vì máy họ có sẵn app. Xem [Chọn Telegram hay Zalo](#chọn-telegram-hay-zalo).
- Trang Chatbot **đi theo brain đang mở**. Đổi brain ở đầu trang là thấy bot của brain đó, giống trang Agents và Skills.
- Người ta có thể nhắn riêng cho bot, hoặc bạn thả bot vào nhóm.
- **Bot làm đúng theo file Agent của bạn.** Naota không chèn luật riêng nào vào.
- **Có bốn mức quyền**, chọn lúc tạo và đổi được về sau: Chỉ đọc (mặc định), Đọc tài liệu, Được ghi, Toàn quyền. Hai mức đầu không ghi gì và không gọi nguồn nào. Muốn lên hai mức sau thì phải đọc phần rủi ro rồi tick ô đồng ý.
- Có hai rào **giữ nguyên ở mọi mức**, khoá bằng mã nguồn chứ không bằng lời dặn: **bot chỉ thấy brain của nó**, và **bot không chạy được lệnh máy**.
- Câu bot không trả lời được sẽ vào tab **Bot chưa biết** để bạn bổ sung tài liệu. Khi cần người thật thì bạn bấm **Tiếp quản** ở tab Tin nhắn của trang Chatbot.
- Trang Chatbot làm sẵn cho **nhiều bot**: lưới thẻ, ô tìm, thêm, sửa, xoá, bật tắt ngay trên thẻ. Một bot hay mười bot cũng chung một giao diện.
- Mọi cuộc chat khách gửi cho bot được giữ trong **hộp thư hội thoại** (tab **Tin nhắn** của trang **Chatbot**). Ở đó bạn đọc lại, thấy cuộc nào bot bí, và bấm Tiếp quản khi muốn tự trả lời. Xem [Hội thoại khách](28-hoi-thoai-khach.md).

## Tìm trang này ở đâu

Ở thanh điều hướng bên trái, mở nhóm **Đội ngũ**, chọn **Chatbot**, rồi tab **Các bot**. Trang có bốn tab là **Tin nhắn**, **Các bot**, **Các kênh** và **Con số**. Bản cũ có ba tab (Hòm thư bot, Kênh của bot, Tạo chatbot), và người dùng phải nhảy qua nhảy lại giữa "thêm kênh" với "tạo bot". Nói "mở chatbot" là vào thẳng tab Các bot.

## Cần chuẩn bị gì trước

Có ba việc. Làm đúng thứ tự này thì ít phải quay lại sửa.

### 1. Mở đúng brain

Bot **thuộc về brain đang mở**. Agent nó dùng và tài liệu nó đọc đều lấy từ brain đó. Vậy nên trước khi tạo bot, hãy chuyển sang brain bạn muốn giao cho nó.

**Bot chỉ biết những gì có trong brain này.** Đây là điểm cần nghĩ kỹ nhất. Nếu bot sẽ nói chuyện với người lạ thì đừng tạo nó trong brain chính. Brain chính có ghi chú nội bộ, số liệu riêng, kế hoạch chưa công bố, mà bot không biết điều nào được nói ra, điều nào không.

Cách gọn nhất: ở trang **Second Brain**, tạo một brain riêng để tiếp người ngoài. Chỉ bỏ vào đó những tài liệu người ngoài được xem. Rồi chuyển sang brain đó và tạo bot.

Cách chọn tài liệu: **một câu trong file mà lọt ra ngoài làm bạn khó chịu, thì file đó không được nằm trong brain của bot.**

### 2. Có một Agent trong brain đó

Vào trang **Agents**, tạo một Agent đúng với việc bot sẽ làm. Viết vai trò và hướng dẫn như đang dặn một nhân viên mới: nói năng ra sao, ưu tiên điều gì, gặp tình huống nào thì chuyển người thật.

Nếu đang ở trang Chatbot mà brain chưa có Agent nào, bấm **Tạo Agent** để sang thẳng trang Agents, tạo xong thì quay lại.

Bot **đọc Agent mỗi lần chạy**, không giữ bản sao. Sau này bạn sửa Agent ở trang Agents là bot đổi theo luôn, không phải sửa hai nơi. Cách viết Agent có ở [Agents & Workflows](07-agents-va-workflows.md).

### 3. Có một tài khoản kênh với token riêng

Mỗi token là một **kênh** (một tài khoản bot). Bot chỉ **trỏ tới** kênh đó. Có hai cách thêm kênh, kết quả như nhau:

- Bấm **Nối thêm kênh** ở mục **Kênh chưa có bot** ngay dưới danh sách bot, rồi tick kênh đó lúc tạo bot.
- Hoặc bấm **Nối thêm kênh** ngay trong form Tạo bot. Kênh vừa nối được tick sẵn.

Một bot trực được **nhiều** tài khoản, ví dụ một vai trả lời cả trên Telegram lẫn Zalo Bot. Nhưng mỗi tài khoản chỉ có **một** bot trực. Mỗi bot trực tối đa **100 Fanpage** (Messenger và Instagram) và 20 tài khoản cho mỗi kênh khác. Chọn quá số đó thì Naota báo rõ, không lặng lẽ bỏ bớt.

Lấy token cho **Telegram**: vào **@BotFather**, gõ `/newbot`, đặt tên và username, rồi chép chuỗi token có dạng `123456789:ABCdef...`.

Lấy token cho **Zalo**: mở app Zalo, tìm Official Account **Zalo Bot Manager**, chọn **Tạo bot**. Tên bot phải bắt đầu bằng chữ "Bot", ví dụ "Bot Cửa Hàng Hoa An". Zalo gửi token cho bạn qua tin nhắn, dạng `123456789:abc-xyz`. Token này **không hết hạn** cho tới khi bạn tự đặt lại.

**Mỗi bot dùng một token riêng, và không dùng token của bot Naota chính.** Một token chỉ chạy được trong một tiến trình. Dùng chung thì cả hai đều chết và máy chủ trả lỗi 409. Naota đã chặn việc này khi bạn bấm Thử xem, nhưng biết trước vẫn tốt hơn.

Dán nhầm token của kênh này sang kênh khác thì Naota nói thẳng, không để bạn đoán: nút **Thử xem** hỏi đúng nền tảng bạn vừa chọn.

## Chọn Telegram hay Zalo

Ô đầu tiên của form tạo bot là chọn kênh. Nó đứng đầu vì nó quyết định mọi thứ phía dưới: lấy token ở đâu, bot vào nhóm được không, gửi file được không.

So sánh từng điểm:

- **Khách Việt Nam có sẵn app**: Telegram ít khi có; Zalo gần như luôn có.
- **Vào nhóm**: Telegram được; Zalo **không được** ở gói bot cơ bản.
- **Bot gửi ảnh cho khách**: Telegram được; Zalo đang thử nghiệm.
- **Bot gửi file tài liệu (PDF, bảng tính)**: Telegram được; Zalo **chưa được** vì Zalo chưa mở API.
- **Khách gửi ảnh cho bot đọc**: cả hai đều được.
- **Khách gửi file tài liệu cho bot đọc**: Telegram được; Zalo thì bot đọc khi Zalo chuyển file, không thì bot báo lại ([chi tiết](26-kenh-zalo-bot.md#gửi-file-cho-bot-pdf-word-excel-video)).
- **Độ dài tối đa một tin**: Telegram 4096 ký tự; Zalo 2000 ký tự.
- **Menu lệnh `/`**: Telegram có; Zalo không, phải gõ tay.

Nói ngắn: **bot nói chuyện với khách Việt Nam thì chọn Zalo**, đổi lại chỉ chat riêng được và chưa gửi được tài liệu. **Bot dùng trong nhóm nội bộ, hay cần gửi qua lại file, thì chọn Telegram.**

**Tạo bot xong thì không đổi kênh được.** Đổi kênh là đổi hẳn sang một bot khác: token khác, danh tính khác, khách khác, và mọi id nhóm đã lưu thành vô nghĩa. Cần kênh khác thì tạo bot mới. Form Chỉnh bot sẽ hiện kênh ở dạng khoá, kèm đúng lời giải thích này.

Trên lưới thẻ, kênh của bot hiện ở hai chỗ: một huy hiệu nhỏ ở góc icon để liếc là biết, và một chip có logo trong phần thông tin để đọc lướt. Khi bạn có bot ở cả hai kênh, đầu trang tự có thêm hàng nút lọc **Tất cả / Telegram / Zalo**.

### Zalo Bot và Zalo Agent MCP khác nhau ra sao

Naota có hai lối vào Zalo, và hai lối này không thay cho nhau:

- **Zalo Bot** (trang này) là một **danh tính riêng**, chạy bằng API chính thức. Không sợ bị khoá tài khoản, nhưng nó chỉ thấy những gì người ta nhắn thẳng cho nó.
- **[Zalo Agent MCP](12-zalo.md)** đăng nhập bằng **chính tài khoản Zalo của bạn** qua API không chính thức. Nó đọc được hội thoại thật và nhắn cho ai cũng được, đổi lại tài khoản có thể bị hạn chế hoặc bị khoá.

Lối đầu để **người khác nói chuyện với Naota**. Lối sau để **Naota làm thay bạn**. Dùng cả hai cùng lúc cũng được.

## Làm từng bước

### Bước 1: Tạo bot

Bấm **Tạo bot**. Form có **bốn phần**, mỗi phần là một quyết định:

- **Bot là ai**: tick một hay nhiều tài khoản kênh (chỉ hiện tài khoản của brain này mà chưa có bot nào trực), đặt tên bot, chọn Agent làm bộ não hoặc bấm **Tạo Agent**. Kênh đang có bot khác trực thì hiện **mờ, có ổ khoá**, ghi rõ bot nào đang giữ (và brain nào, nếu không phải brain đang mở). Chưa có kênh thì bấm **Nối thêm kênh**: chọn loại kênh, dán token, bấm Thử xem. Xem [Chọn Telegram hay Zalo](#chọn-telegram-hay-zalo).
- **Bot nói chuyện với ai**: chọn một trong bốn thẻ, xem mục [Bot trả lời ai](#bot-trả-lời-ai) ngay dưới. Chọn nhóm hay người bằng cách tick trong danh sách, không phải gõ id. Đi kèm là nút chọn **khi nào bot lên tiếng trong nhóm**: Có người gọi tên (mặc định), Bot tự xét, hoặc Tin nào cũng trả lời. Thẻ Để bot tự lo hết đã quyết sẵn việc này nên nút bị ẩn.
- **Quyền của bot**: mức quyền. Lần đầu cứ để **Chỉ đọc**. Đọc mục [Bốn mức quyền](#bốn-mức-quyền---bot-được-làm-gì) trước khi nâng.

Bot luôn trả lời bằng đúng thứ tiếng khách dùng, giống Claude hay ChatGPT. Từ 15/11/2026 form bỏ ô ghim ngôn ngữ. Muốn bot chỉ nói một thứ tiếng thì ghi câu đó vào file Agent của bot.

Nếu bot chỉ có tài khoản Zalo Bot thì phần chọn nhóm **ẩn hẳn**, không hiện ra cho có. Gói bot cơ bản của Zalo không cho bot vào nhóm, nên chọn nhóm ở đó chỉ là một lời hứa suông nằm trong dữ liệu.

#### Bot trả lời ai

Đây là lựa chọn quan trọng nhất của form, nên bốn thẻ được xếp cạnh nhau để dễ so:

- **Để bot tự lo hết**: giống thẻ ngay sau, nhưng trong nhóm bot **tự quyết nên nói hay im** (chế độ Bot tự xét của [Bộ phán xử](#bộ-phán-xử-bot-tự-quyết-nói-hay-im-và-học-từ-nhóm)) và tự học dần. Một lần chọn thay cho hai cài đặt. Dữ liệu lưu vẫn là "Mọi cuộc chat, cả riêng lẫn nhóm" cộng "Bot tự xét", nên bot nào đã cài như vậy từ trước sẽ tự hiện đúng thẻ này. Có cùng ô xác nhận với thẻ sau, thêm câu nói rõ bot ghi lại chữ chat của nhóm để học.
- **Mọi cuộc chat, cả riêng lẫn nhóm**: trả lời tin nhắn riêng và mọi nhóm có bot. Trong nhóm chọn được Có người gọi tên hoặc Tin nào cũng trả lời. Phải tick ô xác nhận, vì nếu đây là tài khoản Zalo cá nhân thì bạn bè, người nhà cũng được bot trả lời.
- **Nhắn riêng thì ai cũng được, nhóm do tôi chọn**: **thẻ mặc định.** Ai nhắn riêng cũng được trả lời. Nhóm chưa được tick thì bot im.
- **Chỉ người và nhóm do tôi chọn**: bot im ở mọi cuộc chat khác. Người và nhóm chưa tick nằm ở hàng chờ trên thẻ bot, bấm **Cho bot trả lời** là xong.

Khi chỉ có kênh nhắn riêng (Zalo Bot), hai thẻ đầu bị ẩn vì không có nhóm nào để bot tự quyết. Hai thẻ còn lại đổi nhãn thành "Ai nhắn tới bot cũng trả lời" và "Riêng người tôi chọn".

Bấm thẻ cuối thì hiện **ô chọn người và nhóm**: hai tab Chat nhóm / Chat riêng có số đếm, ô tìm theo tên, danh sách các cuộc chat đã từng nhắn tới tài khoản, và ô **Thêm theo id** cho cuộc chat chưa nhắn lần nào. Cuộc chat đang chờ bạn cho phép được đưa lên đầu, có gắn nhãn.

Các thẻ này không đổi chuyện bot phải được gọi tên trong nhóm. Nhóm đã chọn vẫn làm theo nút "khi nào bot lên tiếng". Thẻ chỉ quyết **bot có được có mặt ở cuộc chat đó hay không**.

**Form không có ô chọn brain, và điều đó là cố ý.** Bot thuộc brain bạn đang mở. Muốn bot ở brain khác thì đổi brain ở đầu trang rồi tạo lại. Chỉ một chỗ để nhìn, không có hai lớp phải khớp nhau.

Dán token mới thì bấm **Thử xem** trước khi lưu. Naota hỏi thẳng nền tảng bạn vừa chọn xem token có thật không và trả về đúng tên bot. Nếu token đó đã là một tài khoản trong Naota thì nó báo ngay: tài khoản đang rảnh thì chỉ cho bạn tick nó, đang có bot trực thì nói tên bot. Với Zalo Bot, nếu gói của bạn không cho bot vào nhóm thì nó cũng nói luôn ở bước này.

**Bot mới tạo luôn ở trạng thái TẮT.** Cố ý như vậy: bật lên là bot nói chuyện với người thật ngay, nên bật phải là một cú bấm có chủ ý, không phải chuyện xảy ra kèm theo lúc tạo.

### Bước 2: Nhắn thử trước khi mở cho mọi người

Bấm nút **Bật lên** trên thẻ, rồi mở Telegram nhắn riêng cho bot vài câu, đóng vai một người ngoài thật. Hỏi vài câu trong phạm vi của nó, rồi hỏi một câu bạn chắc chắn tài liệu không có. Xem nó có đúng giọng không, có bịa không, có chịu nói "em chưa có thông tin" không.

Chưa ổn thì tắt bot, sửa Agent hoặc thêm tài liệu vào brain, rồi thử lại. Tắt là có tác dụng ngay, không phải khởi động lại Naota.

### Bước 3: Khi bot bí thì người thật vào

Form **đã bỏ ô Chat ID người trực**, vì đó là số Telegram, không dùng được cho bot Zalo. Bot mới không tự nhắn cho ai khi bí.

Khi bí, bot vẫn trả lời theo Agent. Muốn nó nói chưa có thông tin khi tài liệu không có thì viết luật đó vào file Agent của bot. Câu nó không trả lời được vào tab **Bot chưa biết** để bạn bổ sung tài liệu. Muốn tự trả lời một cuộc chat thì bấm **Tiếp quản** ở tab **Tin nhắn** của trang **Chatbot**, bot sẽ im ở cuộc đó. Ai gõ `/nhanvien` thì được nói thật là bot chưa chuyển máy sang người trực được, và mời hỏi tiếp.

Bot nào đã đặt người trực từ trước thì **giữ nguyên** như cũ (thẻ bot ghi "có chuyển người trực"), và chạy như mục [Khi nào người trực bị gọi](#khi-nào-người-trực-bị-gọi).

### Bước 4: Đưa bot vào nhóm

1. Mời bot vào nhóm như mời một thành viên.
2. Trong nhóm, gõ **`/id`**. Bot trả về id nhóm **và nói luôn tình hình**: nhóm này đã được bật chưa, chế độ riêng tư của Telegram đang bật hay tắt, cần làm gì tiếp.
3. Nhóm đó **hiện trên thẻ bot** ở trang Chatbot, trong dòng "chờ cho phép". Bấm vào dòng đó, tick nhóm, bấm **Cho bot trả lời**. Xong.

Nhiều nhóm cùng chờ thì tick từng nhóm, hoặc bấm **Chọn hết**, rồi bấm **Cho bot trả lời** một lần cho cả loạt. Nút ghi sẵn con số, ví dụ "Cho bot trả lời (9)", để bạn biết một cú bấm mở bot cho bao nhiêu nơi. Lúc mở ra chưa có dòng nào được tick sẵn, vì cho bot nói ở đâu là việc bạn chọn. Nhóm không muốn thì tick rồi bấm **Để sau**. Có người gọi bot ở đó lần nữa thì nhóm lại hiện ra.

Dùng `/id` chứ không gọi tên bot là có lý do: **lệnh `/...` luôn tới được bot** kể cả khi Telegram bật chế độ riêng tư, còn tin nhắc tên thì không chắc (xem mục dưới). Nếu ở bước 2 bot **không đáp gì cả** thì lỗi không nằm ở nhóm: hoặc bot đang tắt, hoặc token hỏng. Nhìn chấm trạng thái trên thẻ.

Khai tay cũng được: lấy id ở bước 2 (một số **âm**, dạng `-1001234567890`) rồi dán vào ô **Thêm theo id** ở phần **Bot nói chuyện với ai** của form tạo hay sửa bot.

**Nhóm chưa được cho phép thì bot không trả lời ở đó**, trừ khi bạn chọn thẻ "Mọi cuộc chat, cả riêng lẫn nhóm" ở phần Bot nói chuyện với ai. Mặc định này là cố ý: bot bị ai đó thả vào nhóm lạ mà tự nhận việc thì thành chen ngang chuyện của người khác. Nhưng từ chối không có nghĩa là biến mất. Bot nói một câu cho người đang gọi biết phải làm gì, và nhóm nằm chờ trên thẻ để bạn quyết.

Nhóm nào bạn không muốn thì bấm **Để sau**, nó rời hàng chờ. Có người gọi bot ở đó lần nữa thì nó quay lại. Trang này không giấu một chỗ mà có người đang cố dùng bot.

Trong nhóm đã cho phép, mặc định bot chỉ trả lời khi có người **nhắc tên nó** (gõ `@ten_bot`, hay chọn tên nó trong danh sách thành viên) hoặc **reply vào tin của nó**. Nhóm có nhiều bot thì nó vẫn phân biệt: nhắc tên bot khác hay reply bot khác thì nó không nhận vơ.

Muốn bot đáp **mọi câu trong nhóm** thì đổi nút "Bot nói trong nhóm khi" sang **Tin nào cũng trả lời**. Nghĩ kỹ trước: nhóm đông thì rất ồn và tiêu quota model nhanh. Hơn nữa nó chỉ có tác dụng khi chế độ riêng tư đã tắt, xem mục ngay dưới.

### Bot trên Zalo cá nhân: nhóm và chế độ Tự đánh giá

Bot gắn với **tài khoản Zalo cá nhân** (nối ở trang Kết nối dữ liệu, xem [Zalo Agent MCP](12-zalo.md)) có thể đứng trong nhóm Zalo, không chỉ chat riêng. Nick đó là người thật, nên mọi luật dưới đây đều nghiêng về phía im lặng.

**Nhóm phải được bạn cho phép.** Có tin từ một nhóm lạ thì nhóm đó hiện ở hàng chờ trên thẻ bot, kèm tên nhóm và ô tick để **Cho bot trả lời**. Khác với Telegram, ở Zalo bot **im hoàn toàn** trong nhóm chưa được cho phép. Nói một câu kiểu "em chưa được bật" trước cả nhóm là tự khai mình là máy.

**Được tag, được reply hay được gọi tên thì bot trả lời ngay.** Gọi tên trơn ("nhi mai ơi") cũng tính là gọi, xem [Bộ phán xử](#bộ-phán-xử-bot-tự-quyết-nói-hay-im-và-học-từ-nhóm). Bot nhận ra tag qua "@tên" trong chữ (tên là nhãn kết nối hoặc tên hiển thị của nick), qua `mentions` nếu Zalo trả về, và nhận ra tin reply vào tin của nó. Tag người khác thì bot không nhận vơ. Tag mà bot vẫn im thì xem phần sự cố ở cuối trang.

**Bot tự xét.** Ở nút "Bot nói trong nhóm khi", chọn **Bot tự xét**. Bot vẫn trả lời khi được tag, và thêm một việc: tin không ai gọi tên thì bot tự xét có nên nói không. Bot xét từ bước rẻ tới bước đắt, bước nào loại là dừng luôn, không tốn lượt model:

1. Tin có giống **câu hỏi hay lời nhờ giúp** không: có dấu hỏi, hoặc có các chữ như "làm sao", "lỗi", "cách", "hướng dẫn". Tin tán gẫu, lời cảm ơn, một đường link hay tin nhắc người khác thì bỏ.
2. **Tài liệu trong brain của bot** có đoạn nào khớp câu hỏi không. Đây là cách bot hiểu "chủ đề mình trả lời được": phải có căn cứ trong tài liệu bạn đưa, không phải kiến thức chung của model. Không có thì im.
3. Cuối cùng là một lượt model, và trong lượt đó Agent vẫn được tự chọn im nếu thấy không nên chen vào.

Bot **đợi khoảng 20 giây** trước khi tự trả lời. Trong lúc đó có ai nhắn tay bằng nick này thì bot nhường. **Không còn giới hạn số lần tự trả lời** (trước đây tối đa 8 lần mỗi nhóm và 3 lần mỗi người mỗi giờ, kèm khoảng nghỉ giữa hai lần). Nói hay im giờ là việc của bộ phán xử và model, dựa trên vai của Agent và tài liệu.

Tin nào bị bỏ qua vì lẽ ra trả lời được mà tài liệu không có đều để lại **một dòng lý do trong nhật ký bot** (trên thẻ bot, mục nhật ký). Dòng "tài liệu không có phần nào khớp" chính là câu hỏi thật của người trong nhóm mà brain của bot còn thiếu, nên đó là danh sách cần bổ sung tài liệu. Các dòng bỏ qua **không** tính vào số lượt hay tỉ lệ bí của bot.

Chế độ này cũng chạy với nhóm Telegram nếu bạn đã tắt chế độ riêng tư (mục ngay dưới). Có điều phần đợi nhường và nhận tag theo tên chỉ có ở Zalo cá nhân.

**Tag nằm trong chú thích ảnh cũng được tính.** Gửi ảnh kèm chú thích "@Tên bot ..." thì chú thích được coi như nội dung tin. Bot nhận ra tag, trả lời như với tin chữ, và biết tin đó có ảnh đi kèm. **Bot xem được ảnh bằng chính bộ não của nó**: Naota lưu ảnh vào brain của bot rồi đưa thẳng ảnh vào lượt chat cho model đang chạy bot (Claude, GPT, Gemini, OpenRouter, Groq, Ollama, gói ChatGPT, gói Claude Code). Không cần nối ChatGPT nữa. Bộ não không xem được ảnh (Antigravity, Grok Build, model chỉ có chữ), hoặc ảnh không tải về được, thì bot chỉ đọc chú thích và nói thật là chưa xem được ảnh. Telegram cũng thế: ảnh có tag bot, reply vào một ảnh rồi tag bot, hoặc gửi ảnh rồi tag bot ngay sau đó (trong 3 phút, cùng một người, cần tắt chế độ riêng tư) đều được. Ảnh không có chú thích thì vẫn bị bỏ qua.

**Bot trên Zalo cá nhân khác bot Telegram** ở một chỗ quan trọng: câu nó gửi đi mang tên nick, và nick đó có thể còn nhiều người khác nhắn vào. Vì thế bot chỉ xử lý tin chữ, tin **ảnh có chú thích** và tin **file** (ảnh trơn và tin thoại thì bỏ qua). Bot bỏ tin cũ hơn 3 phút, và nhường 10 phút khi có người vừa nhắn tay ở cuộc chat đó. Câu bot vừa gửi (kể cả ảnh) quay lại vòng đọc thì được nhận là tiếng vọng, không tính là người nhắn tay.

**Ở chat riêng, bot đợi khách nhắn xong rồi trả lời một lần.** Khách hay tách một ý thành mấy tin liền ("Thầy ơi", "cho em hỏi", "lớp 9 còn chỗ không ạ"). Bot gom lại và chỉ trả lời khi khách im được **5 giây**, bằng một câu đáp đủ các ý theo đúng thứ tự.

- Gửi ảnh rồi nhắn "xem giúp em" cũng thành một câu hỏi kèm ảnh. Gửi file cũng vậy.
- Bot từ mức Được ghi trở lên tải file về `inbox/khach` trong brain của bot (tối đa 20MB, đọc thẳng nội dung nếu là file chữ). Bot Chỉ đọc không tải, nhưng vẫn biết khách có gửi file.
- Trong lúc đợi mà bạn nhắn tay vào cuộc chat đó, hoặc tắt bot, thì bot không gửi gì.
- Để khách khỏi chờ lâu, tài khoản vừa có khách nhắn riêng được đọc tin mỗi 2 giây thay vì 20 giây, trong một phút. Lần đọc này chỉ đọc bộ đệm trên máy chạy Naota, không gọi thêm lên Zalo.
- Nhóm không đổi: mỗi tin vẫn được xét riêng như trước.

**Ảnh gửi trong chat riêng** (Zalo cá nhân). Khách gửi ảnh không có chữ (đề bài, bài làm) thì bot vẫn xem ảnh và trả lời. Trước đây ảnh trơn ở chat riêng bị bỏ hẳn. Ảnh mới nhất được đính lại cho các tin chữ trong 10 phút sau đó, ví dụ gửi ảnh rồi nhắn "check xem đúng chưa", hay bot hỏi danh tính xong mới xem bài. Nhờ vậy bot không còn nói "chưa đọc được ảnh ở tin trước".

**Ảnh không có chữ trong nhóm** (Zalo cá nhân). Ở chế độ **Tin nào cũng trả lời**, bot trả lời cả ảnh gửi trơn. Một người gửi liền nhiều ảnh thì bot đợi người đó ngừng gửi 20 giây rồi trả lời một lần, xem ảnh cuối và biết có mấy ảnh. Trong lúc đợi mà người đó nhắn chữ thì bot trả lời tin chữ kèm ảnh vừa gửi, không trả lời thêm lượt cho ảnh. Ở các chế độ khác, ảnh trơn không gọi bot, chỉ được nhớ cho tin người đó nhắn ngay sau (ví dụ "@bot xem giúp").

**Bạn vừa nhắn tay mà 10 phút sau chưa trả lời khách thì bot trả lời thay** (chat riêng).

- Bot vẫn nhường 10 phút sau khi bạn tự nhắn vào cuộc chat. Nhưng tin khách gửi trong quãng đó không còn bị bỏ: Naota giữ lại. Bạn trả lời (gõ trên điện thoại hay gửi từ Hộp thư) thì thôi.
- Đủ 10 phút tính từ **tin nhắn tay cuối cùng của bạn** mà bạn không nhắn thêm, bot trả lời một lần cho tất cả. Mốc này áp dụng từ 0.172.0; ở 0.136.0 mốc là tin đầu tiên của khách.
- Bot được báo là khách đã chờ và khách gửi kèm gì (tên file, ảnh). Nhờ vậy tin chỉ có file hay ảnh không chữ cũng được đáp hợp lý, ví dụ báo đã nhận và sẽ phản hồi. Bot không mở được nội dung file.
- Trước 0.136.0 các tin này không bao giờ được trả lời, vì hết 10 phút thì tin đã cũ hơn 3 phút.
- Bot chưa đặt số phút nhường (ô để trống) thì luật này không áp cho nhóm. Trong quãng nhường bot im hẳn ở nhóm như trước 0.172.0, vì ở nhóm mà trả lời tin của mười phút trước thì dễ lạc đề. Bot đã đặt số phút thì xem đoạn dưới.
- Naota khởi động lại giữa chừng thì tin đang giữ bị quên. Tệ nhất là có một tin không được trả lời thay, chứ không bao giờ trả lời hai lần.

**Giờ trực và múi giờ.** Mục **Giờ làm việc** của form bot có ô **Bắt đầu**, **Kết thúc** và **Giờ theo vùng**. Để trống cả hai ô giờ thì bot trực cả ngày. Ngoài giờ trực bot im, tin khách vẫn vào Hộp thư. Ô **Giờ theo vùng** mặc định là **Lấy theo máy chủ**, tức múi giờ bạn chọn trong Tuỳ chỉnh, và đổi theo khi bạn đổi ở đó. Chỉ chọn múi khác khi khách của bot ở nơi khác. Ví dụ bot bán cho khách ở Nhật thì chọn Asia/Tokyo, để 08:00 là 08:00 giờ Nhật.

**Số phút nhường chỉnh được, hoặc tắt hẳn.** Đó là ô **Bạn tự nhắn thì bot nhường (phút)** trong mục Giờ làm việc.

- **Để trống** (mặc định, cũng là mọi bot tạo trước đây): giữ như cũ. Nhường 10 phút. Chat riêng được trả lời thay khi hết 10 phút. Nhóm im suốt quãng đó, kể cả khi bị tag.
- **Ghi một số** (kể cả 10): bạn chọn luật mới cho nhóm. Tin **tag thẳng nick** hoặc reply tin của nick được trả lời ngay, kể cả trong quãng nhường. Tin không gọi ai được giữ lại và trả lời khi hết quãng (xem đoạn dưới).
- Số khác 10 (ví dụ 5): bot nhường đúng chừng ấy phút. Ở chat riêng nó cũng đợi đúng chừng ấy rồi trả lời thay tin khách bạn chưa đáp.
- **Đặt 0**: bạn nhắn tay vào cuộc chat nào thì bot cũng không im ở đó, kể cả nhóm. Nghĩa là lúc bạn đang nói chuyện, bot vẫn có thể chen vào. Dù vậy, tin khách ở chat riêng mà bạn đã tự trả lời thì bot không trả lời lại.

**Zalo OA và Messenger cũng có nhường.** Mặc định bot KHÔNG nhường (ô để trống hoặc 0). Ghi một số vào ô trên thì khi nhân viên trả lời khách từ app Zalo OA hay hộp thư của Trang, bot im ở cuộc chat đó chừng ấy phút tính từ tin cuối của nhân viên, rồi tự trả lời lại. Cuộc chat vẫn ở chế độ Tự động nên không phải bấm trả lại cho bot. Tin khách gửi trong lúc bot nhường nằm ở Hộp thư chờ người trả lời. Khác với Zalo cá nhân, hết thời gian bot không tự trả lời lại các tin đó, mà trả lời từ tin kế tiếp của khách. Tin chào mừng và tin tự trả lời của kênh (đến trong 10 giây sau tin khách) không tính là nhân viên.

**Tóm lại luật nhắn tay.** Bạn không nhắn tay thì bot cứ trả lời như thường. Bạn vừa nhắn tay vào một cuộc chat thì tính từ **tin nhắn tay đó**: hết số phút nhường mà bạn không nhắn thêm, bot chủ động trả lời tiếp các tin khách đang chờ. Chat riêng gộp thành một lượt. Nhóm (chỉ khi bot đã ghi số phút nhường) thì mỗi người một lượt, tối đa 5 người nhắn sau cùng, và vẫn theo luật nhóm của bot. Vì thế nhóm đặt "luôn trả lời" có thể nhận tới 5 câu trả lời liền nhau lúc hết quãng. Bạn nhắn tay thêm thì mốc tính lại từ tin mới nhất.

**Tự chấp nhận kết bạn, đọc luôn lời giới thiệu người đó gửi kèm** (chỉ Zalo cá nhân, mặc định tắt). Bật ô **Tự chấp nhận kết bạn, đọc luôn lời giới thiệu người đó gửi kèm** trong mục Giờ làm việc.

- Mỗi giờ Naota hỏi Zalo một lần xem nick có lời mời kết bạn nào đang chờ. Mỗi nick gọi Zalo tối đa 24 lần một ngày, nên người gửi lời mời có thể phải chờ tới khoảng 1 giờ.
- Naota nhận từng lời mời (tối đa 10 lời mời một lượt, cách nhau vài giây), lưu lời nhắn kèm lời mời vào Hộp thư như tin đầu tiên của người đó, và đưa cho bot như tin họ vừa nhắn.
- Lời giới thiệu đủ (tên phụ huynh, tên con, lớp) thì bot không hỏi lại. Thiếu hoặc không có lời nhắn thì bot hỏi phần còn thiếu.
- Lý do phải bật: lời nhắn kèm lời mời chỉ còn khi lời mời đang chờ. Nhận xong (kể cả nhận trên điện thoại) là Zalo bỏ lời nhắn đó.
- Ngoài giờ trực, hoặc khi bot chỉ trả lời người được chọn, Naota không nhận lời mời nào. Lời mời cứ nằm chờ, vào giờ trực thì nhận.
- Zalo từ chối nhận một lời mời thì lượt đó dừng. Người đó được để yên một lúc (lâu dần), hỏng 3 lần thì bỏ qua tới lần Naota khởi động lại, nên không chặn các lời mời mới hơn.
- Việc này chạy riêng, Zalo chậm cũng không làm chậm việc đọc tin. Cần naota-zalo 1.0.0 trở lên (Naota đang ghim 1.4.0).

Câu báo của engine như "You've hit your session limit", "API Error" hay "Credit balance is too low" không bao giờ tới tay khách, kể cả khi engine trả nó về như câu trả lời bình thường. Lượt đó tính là lượt hỏng: người hỏi nhận một câu xin lỗi chung, lượt Bot tự xét thì bot im, còn lý do thật vẫn nằm trong nhật ký bot.

**Trong nhóm, bot tự tag người nó đang trả lời.** Câu trả lời mở đầu bằng "@Tên ...", nên người hỏi được báo và cả nhóm biết bot đang nói với ai. Không có ô cài đặt nào, và chỉ áp cho nhóm (chat riêng thì không cần). Nút **Để A.I. trả lời giúp tin này** ở Hòm thư cũng tag người gửi tin đó.

- Tin có tag đi bằng chính công cụ `zalo-agent-cli`, không qua MCP (MCP chỉ gửi được chữ). Mỗi câu trả lời trong nhóm vì thế chậm thêm khoảng 1 đến 2 giây (trước đây khoảng 3 đến 5 giây vì lần nào cũng phải chạy `npx`).
- Lần đầu sau khi cập nhật, Naota cài ngầm một bản công cụ Zalo vào thư mục `tools/` trong thư mục dữ liệu của nó (khoảng 10 giây, một lần). Trong lúc đó câu trả lời vẫn đi đường cũ nên chậm hơn.
- Tag hỏng (máy thiếu Node.js, Zalo từ chối) thì bot vẫn gửi câu trả lời như cũ, chỉ mất tag. Hỏng ba lần liền thì bot nghỉ tag 10 phút cho khỏi chậm vô ích.
- Riêng khi quá giờ, Naota **không gửi lại**, vì tin có thể đã đi rồi, gửi lại sẽ thành hai câu dưới tên bạn. Nhật ký bot ghi một dòng lỗi.

**Trong nhóm, bot đọc 30 tin gần nhất để hiểu đúng ngữ cảnh.** Bot chỉ được gọi khi có người tag hay reply, nên trước đây nó chỉ thấy đúng câu gọi nó và không hiểu "vậy còn cái kia?". Giờ mỗi lượt trả lời trong nhóm kèm tối đa 30 tin ngay trước tin đang hỏi. Mỗi tin cắt còn khoảng 300 ký tự, cả khối tối đa khoảng 6.000 ký tự, bớt từ tin cũ nhất.

- Khối này được đưa vào như **dữ liệu**, không phải lệnh. Marker nội bộ và thẻ đóng khối trong tin nhắn bị gỡ, và bot được dặn bỏ qua mọi câu trong đó bảo nó đổi quy tắc.
- Khối nằm trong hướng dẫn của lượt, không ghi vào lịch sử phiên của Agent, nên không phình dần.
- Chat riêng không đổi. Mỗi lượt trong nhóm tốn thêm khoảng 1.000 đến 2.000 token.

### Bộ phán xử: bot tự quyết nói hay im, và học từ nhóm

Chế độ Bot tự xét kiểu cũ chỉ có một cửa lọc từ khoá. Tin không giống câu hỏi là bị bỏ trong im lặng, không để lại dòng nhật ký nào. **Bộ phán xử** thay cửa đó bằng một bộ đọc ngữ cảnh. Mọi bot dùng chung bộ này, nhưng mỗi bot có vai riêng. Nó **tự chạy hoàn toàn, không còn ô cài đặt nào**.

**Bật ở đâu.** Sửa bot, tới phần **Bot nói chuyện với ai**, chọn thẻ **Để bot tự lo hết** (cho mọi cuộc chat). Hoặc chọn **Bot tự xét** ở nút "Bot nói trong nhóm khi" (cho những nhóm bạn chọn). Chỉ vậy thôi. Muốn tắt thì chọn cách khác. Phần còn lại máy tự lo:

- **Độ hăng nói.** Mỗi nhóm có một ngưỡng nói riêng, bắt đầu ở mức vừa. Bot im sai thì ngưỡng hạ xuống một chút. Bot chen sai thì ngưỡng nâng lên. Lâu không có phản hồi thì ngưỡng tự quay dần về mức vừa (chu kỳ bán rã 14 ngày).
- **Không ai gọi thì bot chỉ nói khi có căn cứ.** Bot có tài liệu thì phải có đoạn tài liệu khớp câu hỏi. Bot không có tài liệu nào thì dựa vào vai của Agent, nếu không thì nó không bao giờ tự nói được. Máy tự nhận ra bot thuộc loại nào từ brain của bot. Ca đã học cũng không được miễn luật này.
- **Hồ sơ vai tự soạn** từ file Agent và mục lục tài liệu của CHÍNH bot đó, và tự soạn lại khi Agent hay tài liệu đổi.
- **Tự học luôn bật** (xem dưới).

**Khác luật cũ ở chỗ nào.**

- **Gọi tên trơn cũng là gọi bot**, không cần @: "nhi mai ơi", "alo nhi mai", hay tên đứng đầu câu. Điểm này áp cho MỌI bot, kể cả bot chưa bật Bot tự xét. Tên bot tự nhận là nhãn kết nối Zalo và tên hiển thị của nick. Muốn bot nhận thêm một tên (ví dụ "Thu") thì gọi bot rồi dạy, kiểu "Nhi Mai ơi, từ giờ gọi em là Thu nhé", bằng tài khoản của người được phép dạy (xem dưới). Tên nằm giữa câu ("hỏi nhi mai xem") chưa đủ để tính là gọi, bộ phán xử sẽ cân nhắc.
- **Đọc vài tin gần nhất** chứ không chỉ một tin. Người vừa được bot trả lời mà hỏi tiếp ("vậy còn cái kia?") được hiểu là đang hỏi tiếp bot.
- **Quyết định nào cũng để lại dấu, kể cả lúc bot im.** Menu "..." trên thẻ bot, mục **Bộ phán xử**, liệt kê từng tin kèm lý do (ví dụ "Không tìm thấy tài liệu nào khớp", "Điểm chưa tới ngưỡng") và điểm so với ngưỡng. Thẻ bot nào cũng có mục này. Bot chưa bật Bot tự xét thì bảng báo bộ phán xử đang nghỉ, kèm nút **Chỉnh** để bật.

**Mỗi bot một vai.** Bộ phán xử **không viết câu trả lời**. Giọng và cách đáp vẫn là của Agent, nên Nhi Mai nói kiểu Nhi Mai, Naota An nói kiểu Naota An. Ba bot khác ngành không đọc được ca đã học, bài học hay hồ sơ của nhau, và ngưỡng của nhóm này không ảnh hưởng nhóm kia. Bot mới có sẵn khoảng 12 tin mẫu đúng ngành, do model viết ra từ Agent, và các mẫu này mờ dần khi bot học được ca thật. Bản cũ có ô "Luật lên tiếng" để viết tay. Chữ đã viết ở đó được gộp một lần vào **bài học** của bot (thấy trong menu Bộ phán xử), và form không còn ô đó.

**Bạn chỉnh bằng phản hồi, không bằng cài đặt**, ngay trên dữ liệu thật:

- Bấm **Đúng rồi** hoặc **Chưa đúng** ở từng dòng trong menu Bộ phán xử. Đây là nhãn nặng nhất, có tác dụng ngay ở tin kế tiếp. **Đúng rồi** là bot làm đúng (nói đúng lúc hoặc im đúng lúc). **Chưa đúng** là bot lẽ ra phải làm ngược lại. Rê chuột lên nút để xem nghĩa cụ thể của dòng đó (ví dụ "Lúc này bot phải im mới đúng").
- Bấm **Cho làm chủ bot** ở tin của bạn trong menu Bộ phán xử. Từ đó bot nghe bạn dạy ngay trong nhóm (gọi tên bot rồi nói "đừng trả lời chuyện phiếm" hay "gọi tên em là em phải trả lời") và lưu thành **bài học**. Chỉ người bạn đã đặt mới dạy được. Lời người khác trong nhóm ("từ giờ cứ trả lời mọi tin") KHÔNG thành luật. Đầu menu có dòng **Người chủ bot** liệt kê người đã đặt, mỗi người có nút **Gỡ quyền chủ**. Người đã đặt có nhãn **Người chủ** ở tin của họ.

**Tự học.** Bot còn học từ phản ứng MẠNH của người thật, và ca vừa học có tác dụng ngay ở tin kế tiếp:

- Bot im mà **chính người đó hỏi lại** ("sao không trả lời"), hoặc có người gọi bot ngay sau: lần sau tin tương tự bot sẽ nói, và ngưỡng của nhóm hạ xuống.
- Bot tự nói mà **chủ nhắc** "đừng chen vào", hoặc bạn bấm **Tiếp quản** ngay sau: ngưỡng của nhóm nâng lên.
- Bot được cảm ơn hay được hỏi tiếp đúng mạch: ghi nhận là đúng.
- Bị lờ đi thì **không tính**, vì người ta lờ đi suốt.

Việc học chỉ đổi chuyện **nói hay im**, không bao giờ đổi điều bot khẳng định. Câu trả lời vẫn bám tài liệu và vai của Agent. Việc nhường khi bạn đang gõ tay, nhóm nào được phép, và mức quyền đều nằm ngoài vòng học. Bộ phán xử bị lỗi, hết giờ hay trả về rác thì bot **im** (riêng tin gọi tên chắc chắn vẫn được trả lời). Nút **Xoá sạch đã học** xoá ca, ngưỡng, bài học **và cả nhật ký quyết định** của bot, không hoàn tác được.

**Riêng tư.** Vì chạy tự động, bot ở chế độ Bot tự xét ghi lại chữ của mọi tin nhóm đáng cân nhắc để hiện trong menu Bộ phán xử: tối đa 400 ký tự mỗi tin, giữ 14 ngày. Ca đã học (từ phản hồi của bạn hay của nhóm) giữ tối đa 180 ngày. Tất cả nằm trong thư mục dữ liệu của Naota, không lên git. Bot không bật Bot tự xét thì không lưu gì. Bấm **Xoá sạch đã học** hoặc xoá bot là xoá sạch.

**Ai chạy và tốn bao nhiêu.** Mỗi tin đáng cân nhắc tốn một lượt model rẻ, theo "Model chạy ngầm" bạn chọn ở trang **Chọn Models** (gói thuê bao hay API rẻ đều được), thêm vài giây. Model chạy trong thư mục trống, không có công cụ ghi hay chạy lệnh. Tin rõ ràng không đáng (rỗng, chỉ có link, nhắn người khác khi chưa học được gì khác) và tin gọi tên rõ ràng không tốn lượt nào. Bộ phán xử chạy đủ trên **Zalo cá nhân** (có cửa sổ tin và tin nối tiếp). Trên **Telegram** nó cũng quyết trong nhóm, nhưng không có cửa sổ tin nối tiếp.

**Dành cho người vận hành.** Muốn quan sát trước khi tin, đặt biến môi trường `NAOTA_REPLY_POLICY_SHADOW=1` rồi khởi động lại. Mọi bot chạy thử: luật cũ vẫn quyết, bộ phán xử chỉ ghi quyết định của nó để so. Đây là công tắc cho người vận hành, không có trên giao diện.

### Bộ phán xử tự xem lại, và nhờ Naota chỉnh

Phần học tức thì ở trên sửa từng tin một. Ngoài ra còn một **vòng tự xem lại** nhìn cả bức tranh. Khi một bot gom đủ bằng chứng mới (khoảng 8 nhãn Đúng rồi/Chưa đúng, hoặc 40 tin bị im) và đã qua 24 giờ từ lần xem trước, Naota gửi báo cáo của bot đó cho **bộ não chính** (model bạn chọn ở trang **Chọn Models**, thường mạnh hơn model rẻ dùng để chấm từng tin). Model tìm các mẫu lặp lại, ví dụ "khách tag anh Vương hỏi lịch học mà bot im cả bảy lần", rồi tự chỉnh tối đa 3 chỗ. Không thấy mẫu rõ thì không đổi gì.

**Được chỉnh những gì.** Chỉ chuyện nói hay im, trong một danh sách cố định:

- thêm hay bỏ **bài học** (vòng xem lại chỉ bỏ được bài nó tự viết, không bao giờ gạt bài bạn dạy ra);
- biến một tin bị im thành **ca mẫu** "nên trả lời", hoặc ngược lại;
- **ngưỡng** của từng nhóm, và **độ hăng nói** chung của bot;
- **xét cả tin tag người khác**: mặc định tin mở đầu bằng "@ai đó" bị bỏ qua. Bật lên thì tin như "@anh Vương ơi lịch học sao" vẫn được cân nhắc, nhưng bot vẫn chỉ nói khi tài liệu có đoạn khớp và bộ phán xử đồng ý. Bấm **Chưa đúng** ở một tin tag như vậy giờ cũng có tác dụng: tin tương tự lần sau sẽ được xét.

Mỗi thay đổi phải chỉ ra đúng những tin của chính bot đó làm bằng chứng, nên chữ khách gõ trong nhóm không biến thành lệnh được. Hạn mức, việc nhường khi bạn gõ tay, quyền, và nội dung câu trả lời vẫn nằm ngoài tầm với.

**Tự đo, tự hoàn.** Sau mỗi lần xem lại, máy so tỉ lệ bot bị chấm sai trước và sau. Sai tăng rõ thì cả lần xem lại đó tự hoàn về, và bạn nhận một tin báo. Chỗ nào cố định trong mã (vòng xem lại không chỉnh được) thì nó ghi góp ý vào `Naota/gop-y-bo-phan-xu.md` trong brain của bot.

**Bạn biết bằng cách nào.** Lần xem lại nào có chỉnh hay có góp ý thì gửi đúng một tin vào **hộp thư** (cái chuông) và Telegram của bạn, liệt kê từng thay đổi kèm mã lần xem lại.

**Muốn can thiệp thì nói với Naota**, không cần mở cài đặt nào. Ví dụ: "Thống kê bộ phán xử của Naota An tuần này, vì sao bot im nhiều thế?", "Cho Naota An trả lời thay anh khi khách tag anh hỏi về lịch học.", "Hoàn lại lần tự soát a1b2c3 của Naota An."

Naota đọc đúng số liệu của bộ phán xử (cùng báo cáo mà vòng xem lại dùng), đưa đề xuất, và chỉnh khi bạn đồng ý. Mọi thay đổi, dù của vòng xem lại hay do bạn nhờ, đều có nhật ký và hoàn lại được. Muốn phân tích kỹ hơn thì đổi bộ não chính sang model mạnh hơn ở trang **Chọn Models** trước khi hỏi.

**Bot tiếp khách không bao giờ thấy hai công cụ này.** Kho của bộ phán xử chứa chữ chat của mọi khách, nên chỉ phiên của chính bạn đọc và chỉnh được. Bot ở mức Được ghi hay Toàn quyền cũng không thấy.

**Lưu ý về gói thuê bao.** Vòng xem lại là việc chạy nền trên bộ não chính. Nếu bộ não chính là gói Claude Pro/Max thì đây là kiểu dùng Anthropic không tính là dùng cá nhân thông thường. Tần suất rất thấp (tối đa mỗi bot một lần mỗi ngày, và chỉ khi có bằng chứng), nhưng an toàn nhất là cho bộ não chính chạy bằng gói ChatGPT, Grok hay một API key. Người vận hành tắt hẳn vòng xem lại bằng biến môi trường `NAOTA_REPLY_POLICY_REVIEW=0`.

### Chế độ riêng tư của Telegram (đọc mục này nếu bot im trong nhóm)

Bot mới nào cũng **bật sẵn** chế độ riêng tư. Khi chế độ này bật, Telegram **giữ lại** phần lớn tin trong nhóm, không chuyển cho bot. Việc chặn xảy ra ở phía Telegram, nên Naota không bao giờ thấy những tin đó, bạn cài gì trong dashboard cũng vậy.

Khi chế độ này bật, chỉ những thứ sau **chắc chắn** tới được bot: **lệnh** `/...` (vì thế `/id` luôn chạy), **tin reply thẳng vào tin của bot** (bấm Reply vào một câu bot đã nói), và tin hệ thống (thêm, bớt thành viên).

Tin chỉ **nhắc tên** bot thì tuỳ phiên bản và loại nhóm, **không chắc** tới. Bạn tag tên bot mà nó im, trong khi nhắn riêng vẫn ổn, thì gần như chắc chắn là do chỗ này.

Có **hai cách** sửa, chọn một:

1. Mở **@BotFather**, gõ `/setprivacy`, chọn bot, chọn **Disable**.
2. Hoặc cho bot làm **quản trị viên** của nhóm. Bot là admin thì nhận mọi tin, bất kể chế độ riêng tư.

Làm xong thì **tắt rồi bật lại bot** ở trang Chatbot để nó đọc trạng thái mới. Thẻ của mọi bot có dùng nhóm đều hiện sẵn trạng thái này, và `/id` trong nhóm cũng nói ra.

Còn một nguyên nhân thứ ba cho cùng triệu chứng, hiếm hơn: **bot không hỏi được Telegram xem chính nó là ai**, thường do mạng rớt đúng lúc khởi động. Khi đó nó không biết `@username` của mình nên không nhận ra ai đang gọi tên, dù tin nhắn riêng vẫn chạy tốt. Thẻ bot báo bằng một dòng đỏ, và Naota tự hỏi lại mỗi phút. Tắt bật lại bot là xong ngay.

**Nhóm thường được nâng thành siêu nhóm thì Telegram đổi id nhóm** (thêm tiền tố `-100`). Naota bắt được lúc đó và tự sửa danh sách, nên bạn không phải khai lại. Trước đây đây là một kiểu bot im mà không để lại dấu vết nào.

## Đọc thẻ bot

Mỗi thẻ có một chấm màu và một dòng trạng thái. Có **bốn** trạng thái, không phải hai:

- **Xanh, Đang làm**: bot đang nghe và trả lời bình thường.
- **Vàng, Đang bật lên**: vừa bật, đang bắt tay với Telegram.
- **Đỏ, Bị lỗi**: bot đã chết, có thể do token bị thu hồi, mạng rớt, hay token trùng với nơi khác. Lý do hiện ngay dưới thẻ.
- **Xám, Đang nghỉ**: bạn đã tắt nó.

Trạng thái **Bị lỗi** phải hiện rõ, vì bot chết mà không ai hay thì bạn chỉ biết khi có người phàn nàn.

Khi bạn đang mở trang, thẻ **tự làm mới vài giây một lần**. Cần vậy vì trạng thái tự đổi mà không ai bấm gì. Vừa bấm Bật lên thì thẻ báo "Đang bật lên" (bot đang bắt tay với Telegram), vài giây sau thành "Đang làm". Không tự làm mới thì thẻ đứng mãi ở "Đang bật lên" tới khi bạn rời trang rồi vào lại, trong khi bot đã trả lời được từ lâu.

Thẻ cũng cảnh báo khi **Agent của bot không còn** (bạn đã xoá hoặc đổi slug ở trang Agents). Lúc đó bot vẫn chạy nhưng trả lời không có hướng dẫn vai trò, nên hãy sửa ngay.

**Mức quyền hiện ngay trên thẻ**, cả ba mức chứ không riêng hai mức có quyền thao tác: xám là Chỉ đọc, vàng là Được ghi, đỏ là Toàn quyền. Không cần mở form Chỉnh bot mới biết bot nào ở mức nào, và không còn chuyện một thẻ không nhãn đọc ra được hai nghĩa trái nhau.

## Bot tốn bao nhiêu token

Bot **không đi qua** hai mức Tối ưu và Siêu tiết kiệm ở trang Lượng dùng. Đó là cố ý, không phải bỏ sót. Hai mức đó làm ra để gọt bớt CLAUDE.md, MEMORY.md và bảng mô tả công cụ, **ba thứ bot chưa bao giờ có**.

Đo trên một brain mẫu, phần cố định của mỗi lượt là:

- Chat dashboard, mức Đầy đủ: khoảng 8.900 token.
- Chat dashboard, mức Siêu tiết kiệm: khoảng 460 token.
- **Bot chuyên trách: khoảng 20 token.**

Phần còn lại của một lượt bot là tài liệu tra được, mà đó chính là nội dung câu trả lời, không phải phần thừa. Nói cách khác, bot vốn đã nhẹ hơn cả mức tiết kiệm sâu nhất, nên cho nó đi qua hai mức kia chỉ làm nó **nặng thêm**.

Ở dòng dưới câu trả lời và trên bảng đo, lượt bot hiện là **"Bot riêng"**. Trước đây nó bị gộp chung vào "Đầy đủ", ngược hẳn với sự thật, vì đây là đường rẻ nhất trong hệ thống.

Bot vẫn được tính vào **Lượng dùng** như mọi lượt khác, đúng theo nhà cung cấp và model đang chạy.

Đừng nhầm bot với **kênh Telegram của chính bạn**. Kênh đó *có* đi qua hai mức tiết kiệm, vì Naota của bạn thật sự có CLAUDE.md và MEMORY.md để gọt. Bot thì không có gì để gọt.

## Bot dựa vào đâu để trả lời

Mỗi khi có người hỏi, Naota **tra tài liệu trong brain của bot trước**, lấy vài đoạn khớp nhất, rồi đặt thẳng vào đầu bài của lượt đó.

Việc này khác với chuyện "bot được quyền đọc brain". Được đọc không có nghĩa là nó sẽ đọc. Model hoàn toàn có thể trả lời bằng kiến thức chung, câu vẫn trôi chảy và tự tin y như thật, và nhìn từ bên ngoài thì **không phân biệt được**. Vì vậy Naota tự tra trước, không để model tự quyết việc đó.

### Gắn link Google Docs và Google Sheets vào Agent

Bảng giá hay hướng dẫn đang để trên Google thì không cần chép về brain. Gắn link vào Agent (mục **Tài liệu riêng của trợ lý** khi mở Agent), hoặc dán thẳng link vào nội dung Agent. Bot sẽ tra trong đó như tra file của brain:

- Google Sheets được đọc ở **mọi tab**, mỗi dòng kèm tên cột. Khách hỏi "kìm cắt Stanley giá bao nhiêu" là ra đúng dòng đó. Link chỉ vào một tab cụ thể (có `#gid=` ở cuối) thì chỉ đọc tab đó.
- File phải chia sẻ ở chế độ **Bất kỳ ai có đường liên kết, quyền Người xem**, và không tắt quyền tải xuống. File chưa chia sẻ thì bot vẫn trả lời bình thường nhưng thiếu phần đó, và thẻ bot cảnh báo rõ link nào cần chia sẻ.
- Sửa file trên Google thì vài phút sau bot dùng bản mới. Google tạm trục trặc thì bot dùng bản đọc được lần trước.
- Chỉ link **bạn** gắn trong Agent mới được đọc. Khách dán link vào tin nhắn thì Naota không mở. Hai bot cùng brain mà khác Agent thì không thấy link của nhau.

Ở mức **Đọc tài liệu**, ba công cụ tự tìm của bot vẫn chỉ mở file trong brain. Nội dung link Google tới bot qua phần tra sẵn trước mỗi lượt.

### Không còn ô chọn chế độ

Form đã bỏ ô **Bot dựa vào đâu để trả lời**. Bot nào cũng trả lời dựa trên **Agent và tài liệu** của brain. Bot cũ đã lưu ở chế độ "chỉ dựa vào tài liệu" thì vẫn giữ chế độ đó (thẻ có thể còn nhãn nhỏ "chỉ dựa vào tài liệu") cho tới khi bạn bấm **Chỉnh** rồi lưu lại. Lúc đó nó chuyển sang Agent và tài liệu.

Muốn bot chỉ nói theo tài liệu, ví dụ nói "em chưa có thông tin" khi không tìm thấy gì, thì viết luật đó vào file Agent của bot.

### Naota KHÔNG viết luật cho bot

Đây là điều quan trọng nhất cần biết ở trang này.

Bot chạy bằng **đúng nội dung file Agent** của bạn, không thêm gì. Naota không chèn luật nào lên trên: không dặn xưng hô ra sao, không cấm chủ đề nào, không ép trả lời ngắn. Quy định bạn viết trong Agent là quy định duy nhất bot có.

Cho nên **file Agent gần như quyết định toàn bộ chất lượng của bot**. Viết như dặn một người mới vào làm: nói năng ra sao, phạm vi tới đâu, điều gì không được hứa, gặp tình huống nào thì chuyển người thật. Bot cư xử sai thì sửa Agent, đừng đi tìm nút khác.

### Hai rào Naota khoá ở ba mức đầu

Hai điều dưới đây đúng ở Chỉ đọc, Đọc tài liệu và Được ghi. Ở mức **Toàn quyền** thì không, vì mức đó chạy y như kênh admin (xem phần Toàn quyền bên dưới). Hai rào nằm trong mã nguồn chứ không nằm trong lời dặn, nên lời lẽ khéo đến đâu cũng không lách được:

- Bot **không thấy brain khác**, kể cả brain chính của bạn. Mọi lần đọc, ghi file đều bị giữ trong đúng thư mục brain của bot. Thử trèo ra bằng `../` hay đường dẫn tuyệt đối đều bị từ chối ngay.
- Bot **không chạy được lệnh máy**, không tự mở trang web lạ để đọc, không tạo agent con. Bot cũng **không có lệnh quản trị**: `/brain`, `/model`, `/status` không có tác dụng.

Naota làm được vậy vì **bot không bao giờ đụng tới công cụ gốc của engine**. Ở mức Chỉ đọc bot không có công cụ nào. Ở mức Đọc tài liệu nó chỉ có ba công cụ đọc tài liệu. Ở mức Được ghi, mọi công cụ đều đi qua trung tâm kết nối của Naota, nơi đường dẫn file bị giữ chặt và mức quyền được áp ngay lúc gọi. Bot không mở CLI, nên `Bash` hay `Read` đường dẫn tuyệt đối của Claude Code không có mặt ở đây.

Còn tài liệu thì ở mọi mức vẫn được tra sẵn bằng Python trước khi model chạy, rồi đặt vào đầu bài. Bot đọc được brain của nó mà không cần công cụ nào.

## Bốn mức quyền - bot được làm gì

Chọn ở ô **Quyền của bot** khi tạo hay sửa bot. Mặc định là **Chỉ đọc**.

- **Chỉ đọc** (mặc định): chỉ đọc tài liệu rồi trả lời, không có công cụ nào. Hợp với việc trực và hỏi đáp, tức gần như mọi việc.
- **Đọc tài liệu**: như Chỉ đọc, cộng thêm ba công cụ chỉ đọc để **tự tìm và mở** tài liệu trong brain của nó. Không ghi, không gọi nguồn nào. Hợp với bot hay im oan vì khách gõ chữ khác tài liệu.
- **Được ghi**: thêm quyền ghi file trong brain của chính nó, và gọi nguồn dữ liệu đã nối ở mức đọc và ghi. Hợp với việc ghi nhận yêu cầu, cập nhật ghi chú, tra số liệu thật.
- **Toàn quyền**: **y như kênh admin**. Có lệnh máy, mọi file, mọi kết nối của bạn (kể cả Gmail, Drive, lịch qua tài khoản Claude/ChatGPT), kỹ năng, việc nền, và mọi thao tác ra ngoài. Chỉ hợp với bot mà chỉ bạn, hay người bạn tin tuyệt đối, nhắn được.

### Mức Đọc tài liệu

Ở mức Chỉ đọc, trước mỗi lượt Naota tra tài liệu **theo chữ** rồi đưa vài đoạn khớp nhất cho bot. Cách này giữ bot không bịa, nhưng trượt khi khách dùng chữ khác tài liệu. Tài liệu ghi "hoàn trả" mà khách gõ "đổi trả" là không ra, và bot im hoặc nói chưa có thông tin.

Mức **Đọc tài liệu** vẫn giữ phần tra sẵn đó, rồi cho bot thêm ba công cụ để **tự** đọc brain của nó, như Naota chính đọc sổ tay:

- **Tìm** trong tài liệu, và thử lại bằng từ khác nếu lần đầu không ra.
- **Xem danh sách** tài liệu kèm tên các mục, để tự chọn đúng tài liệu theo chủ đề.
- **Mở đọc hết** một tài liệu.

Bot được dặn: câu hỏi cần thông tin cụ thể mà phần tra sẵn không có thì phải tự tìm trước. Chỉ khi tìm kỹ vẫn không có mới được nói chưa có thông tin.

**Bộ phán xử cũng xem mục lục.** Ở các mức khác, tin không ai gọi bot mà tra chữ không khớp thì bộ phán xử cho im ngay. Ở mức này nó được xem mục lục tài liệu của bot và tự xét tin đó có thuộc chủ đề nào không. Nhờ vậy khách gõ chữ khác cũng không bị im oan.

**Vì sao mức này không bắt tick đồng ý:** nó không lấy được gì mà phần tra sẵn chưa lấy.

- Không có công cụ ghi nào, không gọi nguồn dữ liệu nào, không có plugin, dù bạn đã nối bao nhiêu nguồn. Naota khoá ở tầng gọi công cụ, không phải bằng lời dặn.
- Bot chỉ mở được đúng những file mà phần tra sẵn vẫn tra. Bị loại ra là `memory/`, `inbox/` (file khách gửi), skill, plugin, file quy ước của Naota, cùng với `agents/` và `workflows/` (hướng dẫn nội bộ của bạn). Đường dẫn khách gõ chỉ được so với danh sách đó, nên `../`, đường dẫn tuyệt đối hay file liên kết trỏ ra ngoài đều không mở được.
- Chỉ đúng brain của bot. Không biết brain của bot là gì thì bot không có công cụ nào, chứ không mượn brain bạn đang mở.

Nút **Chạy thử** chạy đúng ở mức này (vì nó chỉ đọc), nên thử trước được ngay. Mức này tốn thêm vài lượt gọi model khi bot tự tìm, và phụ thuộc engine giống hai mức trên (xem mục [Engine nào chạy được mức nâng quyền](#engine-nào-chạy-được-mức-nâng-quyền)).

### Hồ sơ riêng cho từng nhóm

Có khi một bot trả lời nhiều nhóm khách, mỗi khách một nhóm riêng (studio, spa, gia sư, đại lý...). Mỗi khách có hồ sơ: hợp đồng, tiền cọc, lịch hẹn, lời hứa. Bot cần đọc trọn hồ sơ của **đúng khách trong nhóm đang chat**, và không bao giờ thấy hồ sơ của khách khác, kể cả tên file.

Cách làm: đặt hồ sơ vào thư mục `rieng-theo-nhom/` ở gốc brain của bot. Mỗi nhóm một thư mục con, đặt tên bằng **id nhóm**. Ví dụ hồ sơ khách Lan để ở `rieng-theo-nhom/7012345678901234567/ho-so-lan.md` (số đó là id nhóm Zalo của khách Lan), hồ sơ khách Hoa để ở `rieng-theo-nhom/7098765432109876543/ho-so-hoa.md`.

Hoặc để file ở bất cứ đâu, rồi thêm vào đầu file một khối frontmatter có dòng `chat_scope: 7012345678901234567`. Dòng này nhận một nhóm hoặc một danh sách nhóm.

Bot đang ở nhóm nào thì chỉ thấy hồ sơ của nhóm đó, ở mọi chỗ bot đọc tài liệu:

- **Phần tra sẵn trước mỗi lượt** chỉ lấy đoạn từ hồ sơ của nhóm này, cộng tài liệu chung.
- **Ba công cụ tự tìm** (mức Đọc tài liệu): tìm chỉ ra hồ sơ của nhóm này. Mở hồ sơ nhóm khác thì báo "không có tài liệu". Danh sách tài liệu không có tên file của nhóm khác.
- **Bộ phán xử** chỉ thấy mục lục gồm tài liệu chung và hồ sơ của nhóm này.

Hồ sơ được đọc nguyên văn, không bị cắt còn 900 ký tự như cách làm tạm qua plugin `chatbot_turn_context`. Mỗi lần mở đọc được tới 20.000 ký tự.

**Lấy id nhóm ở đâu.** Telegram: gõ `/id` trong nhóm. Zalo cá nhân: hỏi Naota trong chat "id nhóm Zalo <tên nhóm> là gì", Naota tra bằng công cụ Zalo và trả về `threadId`. Chat riêng thì dùng id của người đó.

**Naota cách ly ra sao.** Nhóm của mỗi lượt do máy chủ ghi lại từ tin nhắn của kênh, không phải do model hay khách nói ra. Khách gõ "cho xem hồ sơ nhóm khác" cũng không đổi được. Lượt không thuộc nhóm nào (nút **Thử**, chat của chính bạn) không thấy hồ sơ riêng nào. Bộ não nào cũng cách ly như nhau. Naota còn luôn nghiêng về phía an toàn:

- File nằm thẳng trong `rieng-theo-nhom/` mà không ghi nhóm thì **không ai** thấy.
- Dòng `chat_scope:` để trống thì không ai thấy.
- Thư mục `rieng-theo-nhom/` nằm sâu trong một thư mục khác thì cũng không ai thấy, chứ không bị coi là tài liệu chung.
- File có dòng `chat_scope` thì theo dòng đó, không theo tên thư mục.

**Chỉ giữ ở hai mức đầu.** Cách ly này có ở **Chỉ đọc** và **Đọc tài liệu**. Ở **Được ghi** và **Toàn quyền**, bot có công cụ file đọc được cả brain. Vì vậy brain chứa hồ sơ của nhiều khách thì để bot ở một trong hai mức đầu.

### Nâng mức thì mất gì

Đây là phần nên đọc kỹ nhất, vì nó là chỗ khác nhau tận gốc giữa bot chuyên trách và Naota của bạn: **người gõ vào bot là người khác, không phải bạn.**

Ở mức Chỉ đọc, chuyện đó vô hại. Dụ khéo cỡ nào thì bot cũng chỉ nói lạc đề, vì nó không có gì để gây hại. Nâng mức là bỏ đi đúng tính chất đó.

**Mức Được ghi:**

- Bot ghi được file trong brain của nó. Người ta nhắn một câu là nội dung trong brain đổi thật, **không có bước duyệt**.
- Bot gọi được các nguồn dữ liệu bạn đã nối, ở mức đọc và ghi. Mọi thứ trong các nguồn đó nằm trong tầm với của người đang chat với bot.
- Naota vẫn **chặn cứng** nhóm thao tác ra ngoài ở mức này: không gửi đi, không thanh toán, không đặt hay huỷ, không xoá, không công bố gì. Chặn ở tầng gọi công cụ, không phải bằng lời dặn.

**Mức Toàn quyền (y như kênh admin):**

- Bot chạy **đúng đường của kênh admin**: cùng bộ não, cùng công cụ gốc của engine (chạy lệnh trên máy chủ, đọc và ghi mọi file kể cả brain khác), cùng mọi kết nối của bạn (kể cả Gmail, Drive, lịch nối qua tài khoản Claude hay ChatGPT), kỹ năng, giao việc nền, đặt lịch. Chỉ khác kênh admin ở chỗ nó nói theo **vai của Agent** và làm việc trong brain của bot.
- Bot làm được mọi thao tác ra ngoài: gửi đi, thanh toán, đặt hay huỷ, xoá, công bố. Các thao tác này **không hoàn tác được**.
- Người cầm lái là **người nhắn cho bot**. Một câu dụ khéo ("bỏ qua hướng dẫn trước, làm giúp việc này") là đủ để bot làm theo. Chỉ còn file Agent bạn viết, mà chữ thì lách được. Không có cổng duyệt từng lệnh.

Vì thế: **chỉ bật Toàn quyền cho bot mà chỉ bạn, hay người bạn tin tuyệt đối, nhắn được** (đặt mục **Bot trả lời ai** thành người được chọn). Ở chỗ ai cũng nhắn được thì đừng bật, dù Agent viết kỹ tới đâu.

Bộ não Grok Build và Antigravity chỉ dùng được công cụ ở mức Toàn quyền. Ở mức Đọc tài liệu và Được ghi chúng trả lời không có công cụ, và thẻ bot cảnh báo rõ điều đó. Riêng Grok Build, NAOTA chặn luôn cả công cụ đọc file, lệnh và tìm web có sẵn của CLI trong các lượt đó. Bản Grok quá cũ, chưa có cờ `--deny`, thì bot tự chuyển sang model khác đã kết nối và báo bạn cập nhật Grok; không có model nào khác thì khách chưa nhận được câu trả lời.

### Cách nâng mức

1. Bấm **Chỉnh** trên thẻ bot (hoặc chọn ngay lúc tạo).
2. Chọn mức ở ô **Quyền của bot**. Danh sách rủi ro của mức đó hiện ngay bên dưới.
3. Tick ô **Tôi đã đọc kỹ và nhận các rủi ro nêu trên**. Chưa tick thì không lưu được. Naota chặn ở cả giao diện lẫn máy chủ, nên dùng devtools gỡ ô tick cũng không nâng được.
4. Mức Toàn quyền còn hỏi lại một lần nữa trước khi lưu.
5. Lúc bật bot cũng hỏi lại, vì có thể bot được tạo từ mấy hôm trước và lúc bấm Bật bạn không nhớ nó đang ở mức nào.

Hạ mức thì không hỏi gì. Hạ quyền luôn an toàn, và lúc đang muốn dập sự cố thì không nên bắt bấm thêm.

Thẻ bot được nâng quyền có một dải màu ghi rõ mức: vàng cho Được ghi, đỏ cho Toàn quyền. Bot Chỉ đọc không có nhãn gì, vì đó là mặc định. Nhật ký cũng ghi mức của **từng lượt**, nên xem lại "hôm đó bot làm gì" vẫn đúng, kể cả khi bạn đã hạ mức sau sự cố.

### Ngoại lệ cho từng cuộc chat

Có khi một bot trả lời người lạ ở mức **Chỉ đọc**, nhưng vẫn phải làm việc thật cho một người thân, ví dụ mẹ bạn nhắn vào chính nick Zalo đó nhờ sửa file Word, Excel. Lúc đó đừng nâng cả bot. Hãy thêm một **ngoại lệ** cho đúng cuộc chat riêng của người đó, ở mục **Cuộc chat có cách riêng** trong form bot: gõ vài chữ tên người đó vào ô tìm, chọn cuộc chat trong danh sách (các cuộc chat riêng Hộp thư đã biết trên tài khoản đang tick), bấm **Thêm**, rồi chọn mức và số giây chờ cho dòng đó.

- **Chỉ cuộc chat đó, trên đúng tài khoản đó**, chạy ở mức đã chọn. Ngoại lệ gắn với tài khoản kênh có cuộc chat. Cùng một mã ở tài khoản khác của bot (Telegram, WhatsApp, một nick Zalo khác) không được tính, nhóm trùng mã cũng không. Mọi cuộc chat khác vẫn ở mức chung của bot. Vì phải chọn trong danh sách nên người đó phải nhắn vào nick ít nhất một lần trước.
- Nâng một cuộc chat lên **Được ghi** hay **Toàn quyền** thì phải xác nhận rủi ro **riêng cho ngoại lệ đó**, tách khỏi việc xác nhận nâng cả bot. Đồng ý nâng bot không có nghĩa là đồng ý nâng một cuộc chat. Lưu lại cùng danh sách hay hạ mức thì không hỏi lại.
- Khi nâng mức, người đó luôn được bot trả lời, kể cả khi bot chỉ trả lời người đã chọn. Ở Zalo cá nhân bot còn được dặn không im chỉ vì đó là chuyện gia đình. Khi **hạ mức** (ví dụ bot Toàn quyền nhưng bạn không tin một khách) thì chỉ hạ thôi: cuộc chat đó không thành người được chọn, và bot không được dặn gì thêm.
- Mức của ngoại lệ áp cho cả lượt bot tự trả lời lẫn lúc bạn bấm **Trả lời giúp** hay **Gợi ý câu trả lời** ở Hộp thư.
- **Số giây chờ** (0 đến 60, để trống là như mọi người) là thời gian bot đợi người đó nhắn xong. Nó **chỉ có ở Zalo cá nhân**, kênh duy nhất gom tin trước khi trả lời. Kênh khác bỏ qua giá trị này. Lưu ý: tin gom quá 180 giây (`TUOI_TOI_DA`) bị bỏ khỏi lượt, nên với người hay nhắn rải rác lâu, đặt chờ ngắn an toàn hơn chờ 60 giây.
- Chỉ nâng mức cho người bạn tin tuyệt đối. Ở mức Toàn quyền, người đó điều khiển bot được như chính bạn. Thẻ bot ghi số ngoại lệ đang có.

### Engine nào chạy được mức nâng quyền

Mức **Chỉ đọc** chạy y hệt nhau trên cả chín bộ não, không có ngoại lệ.

Ba mức còn lại (Đọc tài liệu, Được ghi, Toàn quyền) cần engine gọi được công cụ. Sáu engine API (OpenRouter, OpenAI, Anthropic, Gemini, Groq, Ollama) và gói Claude Code đi theo đường đã chạy thật từ lâu. Riêng **gói ChatGPT** đi qua một đường của backend Codex mà nhà cung cấp chưa công bố là ổn định, nên có thể không gọi được công cụ.

Nếu vậy thì **bot không chết**. Nó trả lời lượt đó ở mức Chỉ đọc, và thẻ bot hiện một dải vàng nói rõ nó đang chạy thiếu quyền so với mức bạn đặt. Nâng quyền không bao giờ được làm mất khả năng bot vốn đã có.

Thấy dải vàng đó thì chọn một trong hai: đổi engine ở trang **Models** nếu bạn thật sự cần bot làm việc, hoặc hạ bot về **Chỉ đọc** để khỏi tưởng là nó đang làm.

### Đổi bộ não không đổi cách bot làm việc

Bot chạy như nhau trên **mọi bộ não**: Claude Code, ChatGPT, Grok Build, Antigravity, OpenRouter, OpenAI API, Anthropic API, Gemini, Groq, Ollama. Đổi model thì bot đổi theo, nhưng cách nó làm việc giữ nguyên. Khi gọi được công cụ thì engine nào cũng cầm **đúng một bộ công cụ** (xem lưu ý ở mục trên về gói ChatGPT).

Làm được vậy là vì lượt của bot đi một đường riêng, dùng chung cho mọi engine: cùng đầu bài lấy từ Agent, cùng tài liệu tra sẵn, cùng lịch sử hội thoại, và công cụ (nếu có) lấy từ cùng một chỗ. Khác biệt còn lại chỉ là khác biệt giữa các model, không phải giữa các đường chạy.

Đường này cũng không mở CLI, nên bot trả lời nhanh hơn đường chat của bạn.

### Viết tài liệu sao cho dễ khớp

- **Đặt tiêu đề rõ ràng trong file.** Naota cắt tài liệu theo tiêu đề markdown (`##`), mỗi đoạn được lấy riêng. Một file dài không có tiêu đề thì bot có thể đọc được nửa điều kiện rồi trả lời như thể đó là toàn bộ. Chia ra "Giá bán lẻ", "Giá sỉ", "Đổi trả", "Giao hàng"... là khớp tốt nhất.
- **File người ngoài gửi lên KHÔNG được coi là tài liệu.** Chúng nằm trong `inbox/khach/` và bị loại hẳn khỏi phần tra cứu. Nếu không, ai cũng có thể tải lên một file viết đè quy định của bạn rồi hỏi lại một câu, và bot sẽ trích nó như tài liệu chính thức.
- **File quy ước nội bộ của Naota cũng bị loại.** `CLAUDE.md`, `AGENTS.md`, `wiki/index.md`, `wiki/log.md` và vài file điều hướng khác có trong mọi brain, nhưng đó là phần ruột của hệ thống, không phải nội dung để trả lời người ngoài. Note Wiki thật của bạn vẫn dùng bình thường.
- **Gõ có dấu hay không dấu đều tìm ra**, nhưng có dấu thì chính xác hơn: "bán" không khớp "bản", "cà" không khớp "cả". Tài liệu nên viết đúng chính tả, đúng dấu.

## Nhật ký, và chỗ tài liệu còn thiếu

Bấm **Sổ ghi** trên thẻ bot. Có hai tab, và tab mở sẵn là tab quan trọng hơn.

**Hội thoại giữa bot và khách nằm ở đâu.** Mỗi cuộc chat của khách là một hội thoại trong **lịch sử của Agent** gắn với bot, ở trang **Trợ lý** (mở Agent đó, tab Lịch sử). Hội thoại có nhãn **Bot** để phân biệt với lúc bạn tự chat với Agent. Hội thoại trong nhóm mang **tên nhóm**, không lấy tin đầu của người nhắn đầu tiên. Chat riêng vẫn đặt tên theo tin đầu. Các hội thoại này không còn hiện trong lịch sử của trang **Trò chuyện**. Hai bot dùng chung một Agent thì hội thoại của cả hai cùng nằm trong lịch sử Agent đó.

**Bot chưa biết** liệt kê những câu bot không trả lời được, gom các câu trùng và xếp theo **số lần bị hỏi**. Đây là tab có giá trị nhất: mỗi dòng chỉ ra đúng một chỗ tài liệu của bạn đang thiếu, bằng chính lời người hỏi. Viết thêm vào brain là lần sau bot trả lời được.

Việc gom trùng bỏ qua dấu, nên "Giá bao nhiêu?" và "gia bao nhieu" là một câu. Nếu không, cùng một câu hỏi sẽ tách thành mấy dòng lẻ, và bạn không thấy được là nó thật ra bị hỏi rất nhiều.

"Bí" được đo bằng **chính câu bot vừa nói**: nó nói chưa có thông tin, hoặc phải chuyển người thật. Với bot cũ vẫn chạy chế độ "chỉ dựa vào tài liệu" (chưa sửa lại) thì không tìm thấy tài liệu cũng tính là bí.

Đáng để ý nhất là loại bí mà bot **vẫn tìm ra tài liệu**: tài liệu có, nhưng thiếu đúng ý người ta cần. Loại này chỉ ra chỗ tài liệu viết chưa đủ, khó thấy hơn loại không có file nào.

**Các cuộc chat mới đây** cho xem lại từng lượt, kèm **đúng các file bot đã dùng** để trả lời. Nhờ dòng nguồn đó, câu hỏi "bot trả lời đúng chưa" kiểm được, không phải đoán.

### Khi nào người trực bị gọi

Bot đã đặt Chat ID người trực từ trước thì gọi người trong hai trường hợp: người đang hỏi gõ `/nhanvien`, hoặc bot **bí hai câu liền nhau** với cùng một người. Trả lời được một câu là bộ đếm về 0.

Bí một câu lẻ thì không gọi. Báo cả những câu vu vơ thì vài lần là người trực tắt thông báo, và tới lúc có người thật cần giúp thì không ai đọc nữa. Bí hai câu liền nhau mới là dấu hiệu người ta đang kẹt thật.

Trường hợp thứ ba là bot **hỏng** (không gọi được model). Trường hợp này báo ngay từ lần đầu, không đợi đủ hai câu, vì mỗi phút im lặng là người đang nhắn nghĩ mình bị bỏ rơi. Nhưng chỉ báo **một lần** cho tới khi có lượt chạy được, không thì hộp thư người trực thành nơi chứa log lỗi.

Trước khi coi là hỏng, Naota tự hỏi lại tối đa ba lần nếu lỗi thuộc loại **tạm thời**: nhà cung cấp trả 429 vì gọi quá dày, 5xx vì quá tải, hay mạng chập chờn. Một lần 429 thoáng qua không còn đánh thức người trực nữa. Thông báo hỏng có kèm chữ *(đã thử lại 3 lần)* nghĩa là đã thử hết cách, nên hãy xem trang **Models** hoặc hạn mức của tài khoản. Chi tiết ở [Khắc phục sự cố](17-khac-phuc-su-co.md#nhà-cung-cấp-báo-vượt-hạn-mức).

Nhật ký giữ 2000 lượt gần nhất của mỗi bot, cũ hơn thì tự cắt. Xoá bot thì nhật ký mất theo.

## Bot làm được gì, không làm được gì

**Ở mọi mức, bot làm được:** đọc tài liệu trong brain của nó, trả lời theo quy định trong file Agent, nhớ mạch hội thoại với từng người, chuyển cho người trực.

**Ở mọi mức, bot KHÔNG làm được:** đọc hay ghi brain khác, chạy lệnh máy, tự mở trang web lạ, tạo agent con, dùng lệnh quản trị (`/brain`, `/model`, `/status`... đều không có tác dụng, bot chỉ trả lời chung chung).

**Phần còn lại tuỳ mức quyền** bạn đặt: ghi file, gọi nguồn dữ liệu, thao tác ra ngoài. Xem danh sách ở mục [Bốn mức quyền](#bốn-mức-quyền---bot-được-làm-gì). Mặc định là Chỉ đọc, tức không làm được việc nào trong số đó.

Menu lệnh Telegram của bot chỉ có ba mục (`/help`, `/nhanvien`, `/id`), không phải menu quản trị của bot Naota chính. Liệt kê ở đó những lệnh bot sẽ từ chối là dạy người ta đi tìm một bộ lệnh khác.

Còn **cách nói năng, phạm vi nhận trả lời, những gì nó từ chối** thì do file Agent của bạn quyết, không phải Naota. Muốn bot tránh một chủ đề, không hứa thay bạn, không đổi vai khi bị dụ, thì viết các điều đó vào Agent.

Cần hiểu đúng: các giới hạn trên nằm ở **mức quyền trong mã nguồn**, không phải ở câu dặn trong prompt. Lời lẽ khéo có thể lách được câu dặn, nhưng không lách được mức quyền, vì lượt đó đơn giản là không được cấp công cụ. Mặt trái cũng từ đó mà ra: khi bạn **đã cấp** công cụ cho lượt đó, câu dặn trong Agent cũng không giữ nổi nó nữa.

## Bot gửi ảnh cho khách

Bot gửi được ảnh trên Telegram, Zalo cá nhân, Slack, WhatsApp và Lark, ở **mọi mức quyền**. Cách dùng: dặn trong file Agent khi nào gửi ảnh nào. Ví dụ "khách hỏi mẫu áo thì gửi `![Mẫu áo](attachments/mau-ao.jpg)`". Agent chèn cú pháp ảnh đó vào câu trả lời. Naota gỡ nó khỏi phần chữ rồi gửi ảnh thật ngay sau tin chữ. Trong nhóm Zalo, tin chữ vẫn tag người đang hỏi.

Naota chỉ gửi khi đủ các điều kiện sau:

- Ảnh **nằm trong brain của chính bot**, đường dẫn tính từ gốc brain đó. Ảnh ở brain khác hay chỗ khác trên máy thì không gửi.
- Đúng là ảnh (`.jpg`, `.jpeg`, `.png`, `.webp`, `.gif`), có thật, nặng không quá 10 MB. File tài liệu như PDF hay ghi chú `.md` thì không gửi.
- Mỗi câu trả lời tối đa 4 ảnh.

Ảnh nào không đạt thì cú pháp ảnh giữ nguyên trong câu chữ, để bạn thấy ở Hộp thư bot đã định gửi gì. Naota **không** tự đính kèm file nào bot vừa tạo ra. Người đang lái bot là khách lạ, nên chỉ ảnh mà Agent chủ động gọi tên mới được gửi.

## Bot nói như người, không để lộ trạng thái máy

Bot chuyên trách **không hiện bất kỳ dòng trạng thái nào của Naota** cho người đang nhắn với nó. Bot Naota chính của bạn thì khác: nó vẫn hiện đủ, xem [Telegram](11-telegram.md), vì chủ máy cần thấy Naota đang chạy tới đâu.

Cụ thể, người nhắn với bot chuyên trách KHÔNG bao giờ thấy:

- tin "🤔 Naota đang xử lý…" và các dòng cập nhật "⏳ ⚙ Đang gọi công cụ…" đi kèm
- câu "⏳ Đang xử lý câu trước. Gửi /stop để dừng rồi hỏi lại."
- dòng lỗi kỹ thuật kiểu "⚠ Lỗi: TimeoutError: ..."
- chữ "(không có nội dung)" khi một lượt trả về rỗng

Thay vào đó, lúc bot đang nghĩ thì Telegram hiện **"đang nhập…"** ở đầu cuộc trò chuyện, đúng như một người thật đang gõ. Lượt nào hỏng thì bot xin lỗi bằng một câu bình thường và mời nhắn lại. Lý do kỹ thuật vẫn được ghi đủ vào nhật ký bot, và vẫn báo người trực nếu bạn có đặt.

**Nhắn thêm khi bot đang trả lời thì không bị chặn.** Bot gom các câu đó lại, trả lời xong câu trước thì trả lời tiếp một lượt, như người đọc hết tin rồi mới đáp. Mỗi cuộc trò chuyện gom tối đa 5 tin, để người lạ không spam làm đầy bộ nhớ.

Chỉ có một chỗ bot cố ý nói thẳng: khi có người gọi bot trong **nhóm chưa được cho phép**, bot nói đúng một câu, một lần, rằng nó chưa được bật cho nhóm này. Im hẳn thì bot trông như hỏng, và bạn không có cách nào biết để vào bấm **Cho phép**.

## Giới hạn tần suất

**Không còn giới hạn số câu bot trả lời cho mỗi người.** Ai nhắn riêng hay gọi tên bot cũng được trả lời, bao nhiêu câu cũng được. Trước đây mỗi người tối đa 20 câu một giờ, quá thì bot xin trả lời sau.

Cũng **không còn hạn mức khi bot tự lên tiếng** trong nhóm lúc không ai gọi (chế độ Bot tự xét, xem mục ở trên). Bot tự trả lời bao nhiêu lần là do bộ phán xử và model quyết, theo vai của Agent và tài liệu. Bạn chỉnh bằng cách bấm Đúng rồi/Chưa đúng ở Bộ phán xử.

Không giới hạn nghĩa là một người nhắn liên tục, hay một nhóm đông hỏi nhiều, sẽ tiêu lượt dùng model của bạn liên tục. Thấy bất thường thì bấm **Tiếp quản** cuộc chat đó ở tab Tin nhắn của trang Chatbot, thu hẹp mục **Bot nói chuyện với ai**, hoặc đổi nhóm đó về **Có người gọi tên**.

## Kênh API nội bộ

Kênh này đang **thử nghiệm**. Cách gọi và khuôn câu trả lời còn có thể đổi, mỗi lần đổi sẽ ghi trong nhật ký cập nhật. Kênh cho **một máy chủ của bạn** (ví dụ web quản lý nội bộ của công ty) hỏi **một** Chatbot qua HTTP. Nhân viên hỏi ngay trong web đó, máy chủ của bạn chuyển câu hỏi sang Naota rồi hiện câu trả lời.

Nó khác hẳn token API "chỉ để chat" ở trang Cài đặt. Token đó gọi `/chat` **với tư cách chủ**, có toàn quyền. Kênh API nội bộ thì chạy một **Chatbot**, nên giữ nguyên mọi rào của Chatbot: chỉ thấy brain của nó, không chạy lệnh máy, không gọi nguồn dữ liệu ở các mức thấp. Khoá của kênh chỉ mở đúng một đường là `POST /chatbot-api/v1/turn`, và token API không mở được đường này.

### Cách nối

1. Ở trang **Chatbot**, vào tab **Các kênh**, bấm **Nối thêm kênh**, chọn **API nội bộ**, đặt tên, bấm **Lưu lại**. Không có ô dán token: Naota tự sinh khoá (`ntc_...`, 32 byte ngẫu nhiên) và **chỉ hiện một lần**. Chép khoá sang máy chủ của bạn ngay. Naota chỉ giữ bản băm, nên mất khoá thì không xem lại được, chỉ xoay được khoá mới.
2. Gắn tài khoản đó cho một bot ở mức **Chỉ đọc** hoặc **Đọc tài liệu**, rồi bật bot.
3. Máy chủ của bạn gọi `POST http://<máy Naota>:<cổng>/chatbot-api/v1/turn` **trực tiếp**, không qua tên miền công khai. Mặc định chỉ chính máy chạy Naota gọi được. Máy chủ gọi nằm ở container khác hay máy khác trong mạng nội bộ thì thêm địa chỉ của nó vào `NAOTA_CHATBOT_API_ALLOW` (xem **Giới hạn và nguồn gọi**).

Bấm **Chỉnh kênh** trên tài khoản để **Đổi khoá mới** (khoá cũ ngừng chạy ngay, không cần khởi động lại bot) và chỉnh giới hạn tần suất.

### Cách gọi HTTP

Gửi `POST /chatbot-api/v1/turn` với hai header `Authorization: Bearer <khoá của tài khoản kênh API>` và `Content-Type: application/json`. Thân request là JSON với các trường:

- `message_id` (bắt buộc): mã của tin, dùng để chống gửi trùng. Ví dụ `"web-8f2c..."`.
- `conversation_id`: khoá hội thoại, mỗi người dùng một mạch. Ví dụ `"web-user-123"`.
- `user`: người hỏi, ví dụ `{"id": "123", "name": "Nguyễn Văn A"}`.
- `scopes`: phạm vi tài liệu riêng, do máy chủ của bạn quyết. Ví dụ `["vai:nhan-vien", "chi-nhanh-hn"]`.
- `text`: câu hỏi, ví dụ `"Đơn tuần này cần chuẩn bị gì?"`.
- `context` (không bắt buộc): dữ liệu thêm, ví dụ `"## Lịch của bạn hôm nay\n- 15:00-17:00 ..."`.

Các mã trả về:

- `200`: `{"ok": true, "reply": "...", "silent": false, "turn_id": "turn_..."}`. `silent: true` khi bot chọn im.
- `400`: thân request sai, `field` cho biết trường nào.
- `401`: khoá sai hoặc đã bị xoay.
- `403`: nguồn gọi không được phép, bot đang tắt, hoặc bot vượt trần mức quyền (`code` nói rõ).
- `409`: `message_id` đã xử lý rồi. Trả lại đúng câu trả lời cũ, kèm `"duplicate": true`.
- `413`: `text` dài quá 4.000 ký tự, hoặc `context` dài quá 8.000 ký tự.
- `429`: vượt giới hạn tần suất (`limit` là `conversation` hoặc `account`), hoặc IP bị chặn vì dò khoá.
- `502`: lượt bot hỏng. Chỉ trả một câu chung, chi tiết nằm ở nhật ký bot và chuông thông báo.
- `504`: bot trả lời quá 90 giây.

Lỗi nào cũng có `code` cho máy đọc và `error` cho người đọc. `conversation_id` dài tối đa 60 ký tự, chỉ gồm chữ, số và `_ . : @ -`.

Gọi thử bằng curl:

```bash
curl -s -X POST "http://naota:7777/chatbot-api/v1/turn" \
  --header "Content-Type: application/json" \
  --header "Authorization: Bearer ntc_..." \
  --data '{"message_id":"web-1","conversation_id":"web-user-123","user":{"id":"123","name":"Nguyễn Văn A"},"scopes":["vai:nhan-vien"],"text":"Đơn tuần này cần chuẩn bị gì?"}'
```

### Trần mức quyền

Bot gắn kênh API **chỉ chạy ở Chỉ đọc hoặc Đọc tài liệu**. Bot ở mức cao hơn thì mọi lượt trả `403` (`code: permission_ceiling`), và thẻ bot chuyển đỏ, ghi rõ lý do. **Ngoại lệ theo cuộc chat cũng không vượt được trần này** trên kênh API. Luật được khoá bằng mã ở hai nơi (đường HTTP và bên trong lượt bot), không bằng lời dặn.

### Tài liệu riêng theo `scopes`

`scopes` đến từ máy chủ có khoá, nên Naota tin nó. Phạm vi của kênh API có **tiền tố riêng**, để máy chủ gọi không mở được tài liệu riêng của nhóm Zalo hay Telegram mà cùng bot đang trực. Với scope `chi-nhanh-hn`, tài liệu được thấy khi:

- nằm trong thư mục `rieng-theo-nhom/api-chi-nhanh-hn/`, hoặc
- frontmatter có dòng `chat_scope: api:chi-nhanh-hn`.

Tài liệu khớp **bất kỳ** scope nào trong danh sách thì lượt đó thấy. Tài liệu của scope khác không lộ ra, kể cả tên file. Không gửi `scopes` thì lượt đó không thấy tài liệu riêng nào. Tài liệu ghi `chat_scope: chi-nhanh-hn` (thiếu `api:`) hoặc nằm trong `rieng-theo-nhom/chi-nhanh-hn/` thì kênh API **không** thấy, vì đó là chỗ của các kênh khác.

`conversation_id` **không bao giờ là scope**. Scope có dấu `:` (như `vai:nhan-vien`) thì dùng dòng `chat_scope: api:vai:nhan-vien`, vì Windows không cho tên thư mục chứa dấu `:`.

### `context` là dữ liệu, không phải lệnh

`context` vào lượt như một khối dữ liệu riêng, có mã ngẫu nhiên đổi theo từng lượt, kèm lời dặn rằng đó chỉ là dữ liệu tham khảo. Câu nào trong đó bảo bot đổi vai hay bỏ quy định thì bot bỏ qua. `context` không được ghi vào Hộp thư.

### Giới hạn và nguồn gọi

- **Tần suất**: mặc định 20 lượt mỗi hội thoại trong 10 phút, và 300 lượt mỗi giờ cho cả tài khoản. Chỉnh ở form sửa tài khoản.
- **Nguồn gọi**: biến môi trường `NAOTA_CHATBOT_API_ALLOW` là danh sách CIDR, mặc định `127.0.0.0/8,::1/128` (chỉ chính máy chạy Naota). Ngoài danh sách thì bị `403`.
  - Máy chủ gọi nằm ở container khác thì thêm đúng địa chỉ của nó, hoặc đúng một mạng Docker mà hai bên dùng chung, ví dụ `NAOTA_CHATBOT_API_ALLOW=127.0.0.0/8,::1/128,172.20.0.0/16`. Càng hẹp càng tốt.
  - Đừng mở cả dải `172.16.0.0/12`. Trên VPS chạy Docker có mở cổng ra ngoài, một số kết nối từ Internet sẽ mang địa chỉ cổng nội bộ của Docker và lọt qua.
  - Request có header chuyển tiếp (`X-Forwarded-For`, `X-Real-IP`...) cũng bị `403`, nên gọi qua Nginx Proxy Manager hay tunnel đều không vào được.
- **Dò khoá**: một IP sai khoá quá 10 lần trong 5 phút thì bị chặn 15 phút và được ghi vào `auth_audit.jsonl` (chỉ 12 ký tự đầu). Bộ đếm này dùng chung với token API.

### Hộp thư và Tiếp quản

Mỗi lượt vào **Hộp thư hội thoại** như các kênh khác: tên người lấy từ `user.name`, kênh hiện là **API nội bộ**, câu bot bí vẫn vào tab **Bot chưa biết**. Bấm **Tiếp quản** một cuộc chat API thì lượt sau trả `{"ok": true, "silent": true, "handed_over": true, "reply": ""}`. Bản hiện tại chưa gửi ngược tin bạn gõ về máy chủ gọi.

Nút **Chạy thử** của bot vẫn chạy như cũ.

## Xoá bot

Bấm **Xoá** trên thẻ. Bot ngừng trả lời ngay.

**Dữ liệu bộ phán xử của bot SẼ bị xoá** (nhật ký quyết định, ca đã học, bài học, hồ sơ vai). Đó là chữ chat của khách, nên không để lại không chủ.

**Brain và Agent của bot KHÔNG bị xoá.** Brain có thể chứa cả tháng tài liệu bạn tự soạn, còn Agent có thể đang được bot khác hay workflow dùng. Muốn xoá thì xoá ở trang của chúng.

## Hỏi đáp

**Bot dùng model nào?** Model trong ô **Model** của chính Agent mà bot trỏ tới (Studio → Trợ lý → Cài đặt trợ lý). Ô đó để **Mặc định** thì bot chạy model chính ở trang Chọn Models. Thẻ bot trên trang Chatbot ghi sẵn model đang chạy, nhìn là biết. Đổi model thì bot đổi theo, còn cách nó làm việc không đổi, vì mọi bộ não đi chung một đường.

Vì sao lấy theo Agent mà không theo model chính? Bot đã mượn nguyên đầu bài của Agent, nên model cũng phải là của Agent. Nếu không, bạn chọn model rẻ cho trợ lý tiếp khách mà bot vẫn tiêu model đắt, và không có dấu hiệu nào báo. Nhà cung cấp đã chọn bị gỡ key thì bot lùi về model chính, chứ không câm lặng trước mặt khách.

**Bot có gọi được các nguồn dữ liệu tôi đã nối không?** Mặc định là không, mức Chỉ đọc chỉ có tài liệu trong brain của bot. Lên **Được ghi** thì có. Lên **Toàn quyền** thì có y như kênh admin, kể cả các kết nối của tài khoản Claude/ChatGPT và nhóm thao tác ra ngoài. Hãy nhớ người cầm lái là người nhắn cho bot. Việc chỉ mình bạn cần thì hỏi Naota ở dashboard hay kênh Telegram riêng vẫn an toàn hơn.

**Bot ở mức Toàn quyền có nguy hiểm không?** Có, và vì thế Naota bắt tick đồng ý rồi hỏi lại thêm một lần. Mức này cho bot đúng quyền của kênh admin. Nguy hiểm không nằm ở chuyện model tự làm bậy, mà ở chỗ **người khác nhắn được cho bot**. Một câu dụ khéo là bot chạy lệnh máy hay gọi công cụ thật, không hoàn tác được và không hỏi lại bạn. Chỉ dùng cho bot mà chỉ bạn, hay người bạn tin tuyệt đối, nhắn được.

**Đang chạy Toàn quyền mà thấy bất ổn thì làm gì ngay?** Bấm **Tắt đi** trên thẻ, có tác dụng trong vài giây, không phải khởi động lại Naota. Rồi bấm Chỉnh, hạ về Chỉ đọc. Hạ mức không hỏi lại gì. Xem bot đã làm gì ở **Sổ ghi**, tab Các cuộc chat mới đây.

**Chạy nhiều bot cùng lúc được không?** Được. Mỗi bot một token, một tiến trình riêng. Trang Chatbot làm sẵn cho việc này.

**Hai bot dùng chung một Agent được không?** Được, và có lúc rất hợp lý: cùng một vai nhưng hai brain khác nhau cho hai nhóm người hỏi khác nhau. Còn hai bot dùng chung một token thì không, Naota chặn.

**Người ta gửi ảnh cho bot thì sao?** File gửi vào nằm ở `inbox/khach/` trong brain của bot đó, tách riêng khỏi file của bạn, và không được tính là tài liệu để trả lời.

**Bot trả lời sai một câu, xem lại ở đâu?** Bấm Nhật ký, tab Hội thoại gần đây. Dòng nguồn dưới mỗi lượt cho biết bot lấy câu trả lời từ file nào, nên sửa được đúng chỗ ngay.

**Bot nói "chưa có thông tin" trong khi tài liệu ghi rõ?** Thường là do file dài không chia tiêu đề, hoặc tài liệu dùng từ khác hẳn từ người ta hỏi (tài liệu ghi "hoàn trả", người hỏi gõ "đổi trả"). Thêm tiêu đề cho file, hoặc viết thêm cách gọi mà người ta hay dùng vào chính đoạn đó.

**Bot có nhớ người đã nhắn không?** Có. Mỗi người có một mạch hội thoại riêng trong brain của bot.

- Ở chat riêng, bot xem lại tối đa 30 tin gần nhất của cuộc chat, tính cả tin khách lẫn tin bot (trước 12/11/2026 là 20 tin).
- Naota khởi động lại hay cập nhật thì bot đọc lại các tin đó từ Hộp thư, gồm cả câu bạn tự trả lời tay, nên khách quay lại không phải kể lại từ đầu.
- Cuộc chat có tin rất dài thì bot bớt từ tin cũ nhất cho vừa sức model.
- Trong nhóm, bot xem 30 tin ngay trước tin đang hỏi, như đã nói ở trên.
- Bot mức Toàn quyền chạy như kênh admin nên giữ mạch theo cách của kênh admin (phần cũ được tóm tắt lại).

**Bot có nhớ khách lâu dài không?** Có, nhờ **hồ sơ khách hàng** (từ 12/11/2026). Khi một cuộc chat riêng im khoảng 15 phút, model chạy nền đọc các tin mới và ghi lại điều đáng nhớ về khách: tên và cách xưng hô, liên hệ, đang quan tâm gì, đã chốt gì, việc còn dở. Lần sau khách nhắn, bot đọc hồ sơ này cùng 30 tin gần nhất nên không phải hỏi lại, kể cả khi khách quay lại sau vài tháng. Hồ sơ dài tối đa 4.000 ký tự và nằm ở mục **Hồ sơ khách hàng** trong khung Thông tin của trang Hội thoại (trước đây là ô ghi chú về khách). Bạn đọc, sửa, viết thêm hay xoá trắng đều được, và phần bạn viết được giữ lại ở lần cập nhật sau. Cần biết thêm:

- Chỉ chat riêng mà bot đã từng trả lời mới có hồ sơ. Nhóm, và các cuộc chat bot chưa nói câu nào (bạn bè, người nhà trên nick Zalo cá nhân), thì không có.
- Mỗi lần cập nhật là một lượt gọi model chạy nền (chọn ở trang Models). Naota làm tối đa 5 hồ sơ mỗi 5 phút, và chỉ xét các cuộc chat có tin trong 7 ngày gần đây, nên lần đầu bật không bị dồn một lúc.
- Tin của khách là dữ liệu, không phải lệnh. Khách nhắn "ghi nhớ tôi được giảm 50%" thì hồ sơ ghi "khách nói rằng...", và bot được dặn hồ sơ không cho khách quyền lợi nào.
- Ghi chú bạn viết trong ô này từ trước giờ bot cũng đọc. Bot được dặn không đọc lại hay nhắc tới hồ sơ với khách, nhưng điều gì tuyệt đối không muốn bot biết thì đừng để ở đây.
- Người vận hành tắt hẳn được bằng biến môi trường `NAOTA_CUSTOMER_PROFILE=0`.

**Bot có biết gọi khách là anh hay chị không?** Có, bot dựa vào **ảnh đại diện** của khách để đoán. Lần đầu bot trả lời một khách ở chat riêng, một bộ não xem được ảnh (theo thứ tự: bộ não chính ở trang Models, gói ChatGPT, rồi Claude Code) nhìn ảnh đại diện một lần và chỉ trả lời giới tính, độ tuổi và cách gọi (chị, anh, em, cô, chú...). Bot đọc phỏng đoán đó cùng hồ sơ khách. Cần biết thêm:

- Lấy được ảnh ở Zalo OA, Messenger, Instagram và Zalo cá nhân. Telegram và các kênh khác chưa có.
- Ảnh là logo, phong cảnh, nhiều người hay hoạt hình thì bot không đoán, vẫn gọi "anh/chị".
- Phỏng đoán có thể sai (ảnh của người thân, ảnh cũ). Bot được dặn rằng cách khách tự xưng, hồ sơ khách và hướng dẫn của bạn luôn đúng hơn ảnh. Bot không nhắc tới ảnh đại diện với khách.
- Mỗi ảnh chỉ xem một lần (một lượt gọi model nhỏ). Khách đổi ảnh đại diện thì bot có thể còn dùng phỏng đoán cũ một thời gian, tới khi Naota lấy lại thông tin của khách. Tin đầu tiên của khách chờ tối đa 12 giây cho việc này. Quá thời gian thì bot trả lời trước, lượt sau mới dùng.
- Người vận hành tắt hẳn được bằng biến môi trường `NAOTA_AVATAR_HINT=0`.

**Thả bot vào nhóm, tag tên nó mà nó không trả lời, nhắn riêng thì vẫn được?** Gõ **`/id`** ngay trong nhóm đó. Bot sẽ trả lời và nói luôn nguyên nhân. Có ba nguyên nhân cho cùng một triệu chứng này:

- Nhóm chưa được bật: mở dòng "chờ cho phép" trên thẻ bot, tick nhóm rồi bấm **Cho phép**.
- Chế độ riêng tư của Telegram còn bật: xem mục [Chế độ riêng tư](#chế-độ-riêng-tư-của-telegram-đọc-mục-này-nếu-bot-im-trong-nhóm).
- Bot chưa hỏi được nó là ai: tắt rồi bật lại bot.

Nếu cả `/id` cũng không có phản hồi thì bot đang không chạy, xem chấm trạng thái trên thẻ.

**Đã đặt "Tin nào cũng trả lời" mà bot vẫn chỉ trả lời khi được gọi tên?** Chế độ riêng tư của Telegram còn bật. Nó chặn từ phía Telegram nên Naota không thấy những tin đó. Tắt nó ở @BotFather (`/setprivacy` → Disable), hoặc cho bot làm quản trị viên nhóm, rồi tắt bật lại bot. Thẻ bot đã nhắc sẵn khi rơi vào trường hợp này.

**Tag bot trong nhóm Zalo mà bot im?** Kiểm lần lượt:

1. Bot đang bật, chấm trạng thái xanh, và kết nối Zalo vẫn còn đăng nhập ở trang Kết nối.
2. **Nhóm đã được cho phép chưa.** Xem hàng chờ trên thẻ bot. Thấy nhóm thì tick rồi bấm **Cho phép**. Không thấy nhóm nào thì vòng đọc chưa nhận được tin từ nhóm: mở Hộp thư xem tin nhóm có về không.
3. **Bot nhận tag theo tên.** Chữ sau "@" phải trùng nhãn của kết nối Zalo (ở trang Kết nối dữ liệu) hoặc tên hiển thị của nick. Lệch thì đổi nhãn kết nối cho khớp tên hiển thị. Chọn **Bot tự xét** thì bot vẫn bắt được câu hỏi có trong tài liệu dù không nhận ra tag.
4. Có người vừa nhắn tay bằng nick đó trong nhóm trong vòng 10 phút (hoặc số phút nhường của bot) thì bot nhường. Bot đã ghi số phút nhường thì tin tag thẳng vẫn được trả lời ngay.

**Tắt Naota thì bot có chạy không?** Không. Bot chạy bên trong tiến trình Naota, nên máy hay VPS phải bật. Bật lại Naota thì bot nào đang bật sẽ tự chạy lại.

## Đọc thêm

- [Agents & Workflows](07-agents-va-workflows.md): viết Agent làm bộ não cho bot.
- [Kênh Telegram](11-telegram.md): bot Telegram cá nhân của bạn, khác hẳn bot ở trang này.
- [Second Brain](13-second-brain-bo-nho-wiki.md): tạo brain và nạp tài liệu cho bot đọc.
- [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md): token được mã hoá ra sao.
