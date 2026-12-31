# Chatbot (hòm thư bot, tài khoản bot, tạo chatbot)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/28-customer-conversations.md)*

Mọi tin khách nhắn cho **bot chuyên trách** (Telegram hoặc Zalo Bot) và cho **tài khoản Zalo cá nhân** đã nối đều về chung một hộp thư trong Naota. Bạn đọc lại cuộc trò chuyện giữa khách và bot, thấy cuộc nào bot đang bí, và **tiếp quản** cuộc chat khi cần người thật.

Trang này gộp luôn phần Chatbot: **một mục trên thanh bên, bốn tab** (Tin nhắn, Các bot, Các kênh, Con số). Tab Tin nhắn trước đây tên là Hòm thư bot, nay đã đổi tên và làm lại giao diện. Bạn **trả lời khách ngay trong tab Tin nhắn**.

## Mở ở đâu trong Naota

Ở thanh điều hướng bên trái, nhóm **Đội ngũ**, chọn mục **Chatbot**. Trang có bốn tab:

- **Tin nhắn**: mọi tin của khách, ai đang lo cuộc chat nào, trả lời, nhờ Naota soạn.
- **Bot**: các nhân viên A.I. đứng trực các kênh. Kênh đã có bot hiện thành chip trên thẻ bot, bấm chip để sửa hoặc xoá kênh đó. Xem [Chatbot](25-chatbot.md).
- **Kênh**: mọi nick và Page, bot nào đang trực, bật tắt A.I. cho từng nhóm hay từng người.
- **Con số**: A.I. và bạn đã trả lời bao nhiêu, khách phải chờ bao lâu.

Nói bằng lời cũng được: "mở hộp thư khách", "hòm thư bot", "tài khoản bot". Câu "mở chatbot" vẫn đưa tới đúng tab Các bot. Nói mỗi chữ "hội thoại" thì vẫn ra trang Trò chuyện như trước.

## Bốn khái niệm cần biết

Đọc một lần là khỏi phải đoán:

- **Chatbot**: một nhân viên AI, gồm Agent, brain riêng, mức quyền, và những tài khoản kênh nó đứng trực. Một bot trực được nhiều tài khoản.
- **Kênh**: nơi khách nhắn tới. Mỗi kênh có nhiều **nick**: một token bot Telegram, một token Zalo Bot, một tài khoản Zalo cá nhân đã quét QR. Về sau thêm Zalo OA, Facebook, Web Chat.
- **Hội thoại**: một phiên trao đổi với một khách (hoặc một nhóm) trên một kênh.
- **Xem hội thoại**: nơi AI và người thật cùng lo các hội thoại: đọc, tiếp quản, trả lại cho AI.

Bên dưới, kênh nào cũng đưa tin về **một khuôn chung** rồi vào cùng một kho: tài khoản kênh, khách, hội thoại, tin. Hòm thư bot không cần biết tin đến từ Telegram hay Zalo.

## Tab Hội thoại

Trên máy tính, tab này chia **ba cột**: danh sách khách bên trái, khung chat ở giữa, bảng **Thông tin** bên phải. Bảng Chi tiết **đóng sẵn** cho khung chat rộng; bấm nút ⓘ ở góc phải đầu cuộc chat mới mở ra (Naota nhớ lựa chọn này trên trình duyệt đó). Màn hình hẹp hơn 1200px thì bảng trượt ra đè lên khung chat. Chữ trên máy tính cũng gọn hơn: danh sách 14px, tin nhắn 15px, và tin nằm trong một cột giữa vừa tầm mắt.

**Trên điện thoại**: đầu trang không còn chữ "Chatbot", bốn tab chỉ còn biểu tượng (giữ ngón tay hoặc dùng trình đọc màn hình vẫn nghe được tên tab). Mở một cuộc chat là nó **chiếm cả màn hình**. Hàng trên cùng có nút quay lại, tên khách, kênh, và một **nút chế độ** màu tím (ví dụ "A.I. đáp ▾"). Bấm nút đó, một bảng trượt từ dưới lên với ba chế độ, mỗi cái một dòng giải thích, cùng mục **Thông tin khách và cài đặt A.I.** Ô nhập chỉ một hàng, với hai nút tròn: ✨ để Naota soạn hộ, mũi tên để gửi.

**Ai đang lo cuộc chat này.** Máy chủ tính cho mỗi cuộc chat một trạng thái, và mọi chỗ trên trang đều đọc đúng trạng thái đó:

- **Chờ bạn** (vàng): khách chờ mà không ai lo, có người gọi A.I. ở nhóm chưa cho phép, hoặc Naota đã soạn xong và chờ bạn duyệt.
- **A.I. đang xử lý** (tím): A.I. được phép trả lời ở đây và bot đang chạy.
- **Bạn đang xử lý** (xanh): bạn đã chọn Tôi đáp và khách không phải chờ.
- **Chỉ ghi lại** (xám): A.I. không trả lời ở đây (chưa cho phép, kênh chưa có bot, bot đang tắt) và không ai đang chờ.

Mỗi dòng khách có **viền trái** theo màu trạng thái. Ảnh đại diện có **logo kênh** ở góc, kèm tên, giờ, tin cuối (có "A.I. nói:" hay "Bạn nói:" phía trước), **tổng số tin của cuộc chat** (ô xám, ví dụ "11 tin") rồi số tin chưa đọc (ô đỏ). Dòng thứ ba chỉ hiện khi có thẻ: tối đa hai thẻ, cộng "+n". Rê chuột lên dòng thì thấy tên nick hay Page (khi đang xem nhiều nơi) và một câu cho biết chuyện gì đang diễn ra.

Đầu cột trái, từ trên xuống:

- **Ô tìm** (theo tên, số điện thoại, nội dung). Nút **Lọc** là biểu tượng nằm ngay trong ô, mở một menu hai tầng:
  - Lúc nào: tin cuối nằm trong khoảng nào (hôm nay, 7, 30, 90 ngày, tháng trước, đầu tuần, đầu tháng, hoặc chọn ngày trên lịch).
  - Có thẻ, Không có thẻ, Kiểu chat, Bot đang đáp.
  - Tình hình: chưa xem, đợi lâu nhất, đang ẩn.
  - Ai nhắn tin cuối: khách, A.I., bạn.
  - Thông tin khách: có số điện thoại hay email, chỉ chat đã ghim.

  Bộ lọc đang bật hiện thành chip có dấu x ngay bên dưới.
- Hàng dưới có **hai nút thả xuống** (thay cho bốn nút lọc nhanh trước đây hay bị gãy chữ):
  - Bên trái là **ai đang lo**. Nút luôn hiện chế độ đang xem kèm con số, ví dụ "Chờ bạn 4". Bấm vào ra bốn lựa chọn, mỗi cái một dòng giải thích: **Chờ bạn** (khách đang chờ bạn trả lời hoặc duyệt), **A.I. đáp** (A.I. đang tự trả lời khách), **Bạn lo** (bạn đã nhận tự trả lời, A.I. im), **Tất cả** (mọi cuộc chat, kể cả loại chỉ ghi lại). Mở trang lần đầu là ở **Chờ bạn**. Không còn chat nào cần bạn thì trang nói vậy, kèm nút **Xem tất cả**.
  - Bên phải là **hộp chọn kênh**. Bấm vào để mở danh sách nick và Page có ô tick, xếp theo kênh với logo thật. Tick tên kênh là chọn cả kênh. Mỗi nơi có số chat **Chờ bạn**. Không tick gì là xem tất cả. Có ô tìm, nút **Bỏ chọn**, **Xong** và **Quản lý kênh**. Rê chuột lên nút thì thấy tên các nơi đang chọn.

Mọi lựa chọn được nhớ trên trình duyệt. Con số trên tab **Tin nhắn** là số chat **Chờ bạn**.

**"Khách đang chờ" nghĩa là gì** (một trong các lý do của Chờ bạn). Đó là khi khách nhắn cuối, chưa ai đáp, **bạn chưa mở ra đọc** (mở chat là nó ra khỏi Chờ bạn cho tới khi khách nhắn tiếp), tin đó không chỉ là báo kết bạn ("đã đồng ý kết bạn"), và thêm một trong hai điều: đó là chat riêng, hoặc đó là nhóm mà bot vừa **cân nhắc nói rồi im** (vì chưa chắc, hết hạn mức tự nói, hoặc bộ phán xử bị lỗi, trong 24 giờ qua, và bạn chưa bấm Đúng rồi/Chưa đúng). Nhóm cần điều kiện thứ hai vì bot chỉ nói khi được gọi, nên khách nhắn cuối trong nhóm là chuyện thường. Đếm hết vào thì bộ lọc toàn rác. Phải bật Bot tự xét thì mới có dấu "bot cân nhắc" này (xem [Bộ phán xử](25-chatbot.md#bộ-phán-xử-bot-tự-quyết-nói-hay-im-và-học-từ-nhóm)).

**Mỗi nhóm chỉ giữ 1.000 tin gần nhất** (trước đây là 100). Hòm thư giữ hết tin của chat riêng với khách, nhưng mỗi **nhóm** chỉ giữ 1.000 tin mới nhất, tin cũ hơn tự xoá khi có tin mới về. Lý do: kho không phình mãi, và Naota không giữ lời của người lạ trong nhóm lâu hơn mức cần (nick Zalo cá nhân ở nhiều nhóm thì Hòm thư ghi cả những nhóm bot chưa được phép trả lời).
- Lần cập nhật đầu tiên, các nhóm cũ có hơn 100 tin đã bị cắt xuống còn 100 (những tin đó không tự quay lại khi nâng lên 1.000).
- Trước khi cắt, Naota **sao lưu nguyên file kho một lần** (file `customer_conversations.sqlite3.bak-truoc-cat-nhom-...` nằm cạnh file kho) và **tự xoá bản sao lưu sau 14 ngày**. Muốn lấy lại tin đã cắt thì chép bản sao lưu đè lên file kho trong 14 ngày đó.
- Số "tin từng nhận" của hội thoại không giảm theo.

**Tải dần, không làm đơ máy.** Danh sách chỉ tải 40 dòng đầu; cuộn gần tới cuối thì tự tải thêm 40 dòng (hoặc bấm **Xem thêm**). Khung tin cũng vậy: mở một hội thoại chỉ tải 40 tin **mới nhất**, kéo lên gần đầu (hoặc bấm **Xem tin cũ hơn**) thì tải thêm 40 tin cũ hơn và giữ nguyên chỗ bạn đang đọc. Cứ 5 giây, Naota chỉ hỏi những tin **mới hơn tin cuối** rồi chèn vào cuối khung. Đang đọc tin cũ mà có tin mới về thì khung vẫn đứng yên, không kéo bạn đi như trước.

Bấm một hội thoại thì lịch sử tin hiện ở giữa: tin khách bên trái (nền trắng), câu của A.I. (nền tím nhạt) và câu của bạn (nền xanh) bên phải. Tên người gửi và giờ nằm ngay dưới mỗi bong bóng; tên khách chỉ hiện trong nhóm. Đầu cuộc chat có tên khách kèm thẻ của cuộc chat và nút **+ Gắn tag** (mở bảng Chi tiết với bộ chọn thẻ), dòng dưới là kênh, nick và **số tin**. Lượt bot bị hỏng cũng nằm ở đó kèm lý do kỹ thuật, để bạn phân biệt "bot trả lời sai" với "bot đang hỏng". Trang tự làm mới vài giây một lần, không phải tải lại.

## Ai trả lời: đầu cuộc chat và thanh màu

**Khi A.I. được phép trả lời ở đây**, ba chế độ **A.I. đáp**, **Naota soạn**, **Tôi trả lời** nằm ngay trên đầu cuộc chat, bên phải tên khách (trên điện thoại là nút chế độ mở bảng chọn). Rê chuột lên đó thì thấy một câu cho biết chuyện gì đang diễn ra.

Ngay dưới tên khách là một **thanh mảnh** cùng màu với trạng thái, kèm **một câu** (ví dụ "A.I. đã soạn xong câu trả lời, chờ bạn duyệt"). Thanh này **chỉ hiện khi cần bạn** hoặc khi có việc cần bật; lúc A.I. đang lo yên ổn thì nó ẩn đi cho khung chat rộng. Nút đi kèm tuỳ lúc:

- Đang ở Tôi đáp mà khách chờ: **Trả lại cho A.I.**
- **Chưa cho phép**: nút **Cho A.I. trả lời ở đây**. Bot vẫn giữ nguyên quyền trả lời ở các cuộc khác.
- **Có người gọi A.I. ở một nhóm chưa cho phép**: **Cho phép** hoặc **Thôi**.
- **Kênh chưa có bot**: **Tạo A.I. cho kênh này** mở form tạo bot với kênh đó đã tick sẵn.

Mọi thay đổi đều hiện một dòng báo ở đáy màn hình kèm nút **Lấy lại**.

**Naota soạn, tôi duyệt**: lượt bot chạy như thường, nhưng câu trả lời **không được gửi**. Nó nằm ngay **trong khung ô nhập**, phía trên chỗ gõ, nền tím nhạt, và cuộc chat chuyển sang Chờ bạn. Bạn sửa chữ nếu cần rồi bấm **Gửi đi** (ghi vào hộp thư là lời của A.I.), **Viết lại** (nhờ soạn lần nữa) hoặc **Bỏ**. Khách nhắn tin mới khi bản cũ chưa duyệt thì bản mới thay bản cũ. Đổi chế độ không xoá bản đang chờ; bạn tự gửi tay thì bản đó bị bỏ.

**Tắt A.I. ở riêng một cuộc chat**: chọn "Không để A.I. trả lời ở đây" trong bảng Chi tiết. Chỉ cuộc chat đó im, khách khác và nhóm khác vẫn như cũ.

## Trả lời khách và nút "Naota soạn"

Ô nhập có hai nút:

- **Gửi đi**: gửi nguyên văn cho khách. Trên máy tính, bấm **Enter** để gửi, Shift+Enter để xuống dòng. Trên điện thoại, **Enter là xuống dòng** như ở khung chat chính, muốn gửi thì bấm nút gửi.
- **Naota soạn** (trước đây tên "A.I. trả lời", rồi "A.I. soạn"): chữ trong ô là **lệnh cho Naota**, ví dụ "báo giá sỉ 20 thùng, hẹn giao thứ 5". Naota viết thành một câu trả lời lịch sự ngay trong khung ô nhập, ghi rõ lệnh của bạn, kèm Xoá bản này / Soạn lại / Gửi đi.
  - Lệnh của bạn là lời mới nhất của chủ, nên nó thắng tài liệu và cả điều bot từng nói. Ví dụ bot từng nói "đang kiểm tra lịch", bạn gõ "lịch đã chốt 20h ngày 21" thì câu soạn báo đúng lịch đó. Bạn gõ "báo khách là đang kiểm tra" thì câu soạn nói đúng như vậy.
  - Ô trống thì A.I. tự đọc cuộc chat rồi soạn. Trong lúc chờ, chỗ bản nháp hiện khung "Naota đang viết", cho biết đang ở bước nào và đã chờ bao nhiêu giây.
  - **Không bao giờ tự gửi.** Lệnh chỉ A.I. đọc, không đi vào hộp thư.

**Bot học từ câu bạn xác nhận**: trên bản nháp có ô tick **Bot học câu này**, bật sẵn. Ô này hiện khi bản nháp có lệnh của bạn, hoặc khi bạn sửa chữ của bản nháp. Bấm Gửi đi mà ô vẫn tick thì câu đó được ghi vào file `tri-thuc-chatbot/<tên-agent>.md` trong brain (câu khách hỏi, lệnh của bạn, câu đã gửi; mục mới nhất ở trên cùng, cùng một lệnh thì chỉ giữ một mục), và file được gắn vào mục **Tài liệu** của Agent. Lần sau có khách hỏi chuyện tương tự, bot tìm thấy câu trả lời đã xác nhận trong tài liệu. Chuyện riêng của một khách (giảm giá riêng, hẹn giao) thì bỏ tick trước khi gửi. Muốn sửa hay xoá điều bot đã học, mở file đó ra sửa như mọi tài liệu khác.

Dưới tin cuối của khách có dòng **"Bot không trả lời: lý do"** khi bộ phán xử đã ghi lý do (ví dụ "Điểm chưa tới ngưỡng (0.52 / 0.60)"). Kèm theo là nút **Lý do**, mở thẳng bảng Bộ phán xử của bot đó, và nút **Nhờ A.I. trả lời tin này**: A.I. trả lời ngay tin đó và gửi luôn, cuộc chat vẫn ở chế độ Để A.I. trả lời. Nếu đó đúng là tin bộ phán xử đã chọn im, bot còn **học thêm một ca**: lần sau gặp tin giống vậy thì bot sẽ nói. Gửi hỏng mà A.I. đã soạn xong thì câu đó nằm lại trong ô nhập để bạn gửi tay.

Tin đi qua đúng kênh của cuộc chat. Bot Telegram hay Zalo Bot gửi bằng token của tài khoản đó. Zalo cá nhân gửi qua chính tài khoản bạn đã quét QR, **dưới tên bạn** (chữ mờ trong ô nhập nói rõ, ví dụ "Gửi dưới tên Naota An..."). Kênh nào chưa gửi được từ Naota thì ô nhập được thay bằng một dòng nói vậy.

Gửi tay ở một cuộc chat ở chế độ **A.I. tự trả lời** nghĩa là bạn **tiếp quản** cuộc đó: A.I. im với khách này cho tới khi bạn chọn lại Để A.I. trả lời. Nếu không, khách sẽ đọc hai giọng cùng lúc. Chọn **Tôi trả lời** cũng có tác dụng y như vậy mà không cần gửi gì; chọn xong, bạn trả lời trong app của kênh cũng được.

## Bảng Thông tin

- **Khách**: tên, nick hay Page, **số điện thoại** và **email** trên hai dòng riêng (email đánh dấu bằng @).
  - Naota tự điền số điện thoại, email từ tin khách nhắn. Bấm cây bút cạnh mỗi dòng để sửa ngay tại chỗ: Enter để lưu, Esc để thôi, xoá trắng rồi lưu là bỏ.
  - **Thẻ**: thêm, bớt, tạo thẻ mới ngay tại chỗ.
  - Ở chat riêng có **Hồ sơ khách hàng** (trước đây là ô ghi chú): sau mỗi lần chat, A.I. tự ghi những gì cần nhớ về khách, và bot đọc hồ sơ này khi trả lời. Bạn vẫn sửa hay ghi thêm được (lưu khi bạn bấm ra ngoài ô). Hồ sơ đi theo khách, nên sang cuộc chat khác của cùng khách vẫn thấy. Chi tiết ở [Chatbot](25-chatbot.md), mục "Bot có nhớ khách lâu dài không?". Với nhóm thì vẫn là ô **ghi chú** chỉ bạn thấy.
- **A.I. ở cuộc chat này**: ai trả lời (tắt ở đây, hoặc một trong ba chế độ); với nhóm thì thêm **Ở nhóm này, A.I. lên tiếng khi** (Có người gọi tên nó, Lúc A.I. thấy cần, Có tin nhắn bất kỳ); và **Bạn nhắn tay thì A.I. nhường** trong bao lâu. Hai ô sau là cài đặt chung của cả bot, bảng có ghi rõ. Có lối **Vào cài đặt của bot**.
- **Kênh**: logo, tên kênh và nick hay Page.
- **Chặn người này, Ra khỏi nhóm, Xoá cuộc chat**: ba thao tác của menu "..." trên danh sách cũng nằm ở cuối bảng này, cùng chữ và cùng dòng nhỏ cho biết nó có làm trên Zalo hay Fanpage không. **Rời nhóm** (nhóm Zalo) rời nhóm trên Zalo rồi xoá luôn cuộc chat khỏi Naota. Cuộc chat đã xoá không quay lại vì tin cũ: chỉ một tin gửi SAU lúc xoá mới mở lại nó.

Hai điều nên biết:

- Bot đang soạn dở đúng lúc bạn tiếp quản thì bỏ câu đó, khách không nhận hai câu chồng nhau. Câu đã bắt đầu gửi thì vẫn tới khách.
- Tiếp quản tính theo **từng cuộc chat**, không tắt bot. Các khách khác vẫn được bot trả lời.

## Bàn với Agent

Đang xem một khách mà muốn hỏi cách xử lý, nhờ soạn tin, hay dạy bot: bấm **nút hai khung chat** ở đầu cuộc chat (cạnh nút ⓘ), hoặc tab **Bàn với Agent** ở cột phải. Đây là cuộc trò chuyện riêng giữa bạn và Agent đứng sau bot của cuộc chat, xoay quanh đúng khách này. **Khách không thấy gì.** Đầu khung và cạnh mỗi câu trả lời là avatar của chính Agent đó (hình đã chọn, hoặc ảnh tự tải lên ở trang Trợ lý), nhìn là biết đang bàn với ai.

- **Agent đã đọc sẵn** 30 tin gần nhất với khách, hồ sơ khách và các quy tắc bạn đã dạy. Tài liệu thì Agent tự mở khi cần. Bạn cứ hỏi thẳng, không phải dán lại tin nào.
- **Tin gửi khách**: Agent soạn thì tin hiện thành một thẻ. Sửa chữ ngay trong thẻ nếu cần, rồi bấm **Gửi khách** là tin đi thẳng tới khách, như khi bạn tự gõ ở ô trả lời (bot tạm nghỉ ở cuộc chat đó). Gửi xong thẻ mờ đi, có dấu **Đã gửi khách** và giờ gửi, mở lại vẫn thấy. Nút **Chép** chép đúng chữ đang có trong thẻ. Agent không tự gửi gì cho khách.
- **Bài học cho bot**: bạn dặn kiểu "từ giờ khách hỏi X thì báo Y", Agent viết lại thành một bài học để bạn xem. Chọn một trong hai:
  - **Mọi khách**: lưu vào trí nhớ của Agent, bot làm theo với mọi khách từ tin sau. Bài học hiện ở mục **Điều đã học** của Agent với nhãn "Lúc trả lời khách", sửa hay xoá ở đó.
  - **Chỉ khách này**: bot chỉ dùng ở cuộc chat này, kể cả nhóm hay luồng bình luận. Quy tắc hiện ở mục **Bot nhớ riêng cho khách này** trong bảng Chi tiết, có nút X để bỏ.

  Lưu xong vẫn **Lấy lại** được. Quy tắc dài hơn 300 ký tự thì nhờ Agent viết gọn lại trước khi lưu.
- **Gửi kèm ảnh và file**: nút **+** bên trái ô nhập (hoặc dán ảnh thẳng vào ô), tối đa 10 file mỗi tin. Agent mở file ra đọc rồi mới trả lời. Gửi file không kèm chữ thì Agent tự đọc và nói điều đáng chú ý cho khách này. Tin đã gửi vẫn hiện kèm file khi mở lại (file tạm được giữ vài ngày).
- **Dừng giữa chừng**: khi Agent đang trả lời, nút Gửi đổi thành nút **Dừng** màu đỏ. Bấm vào là Agent dừng ngay; câu hỏi vẫn nằm trong cuộc bàn nhưng không có câu trả lời, và lần hỏi sau Agent đọc lại toàn bộ cuộc chat với khách.
- **Hỏi nhanh**: Nên xử lý sao, Vì sao bot nói vậy, Soạn tin chốt, và Dạy bot (điền sẵn chữ "Từ giờ," để bạn gõ tiếp quy tắc).
- **Mỗi khách một cuộc bàn**: mở lại khách là thấy lại đoạn đã bàn. Đổi Agent cho bot thì Agent mới bắt đầu một cuộc bàn mới, cuộc bàn cũ vẫn nằm trong lịch sử của Agent cũ. Cuộc bàn cũng có trong lịch sử của Agent ở trang Trợ lý (nút mở rộng ở đầu khung), và Agent tự học từ các cuộc bàn này như mọi cuộc chat riêng với nó.

Agent trả lời bằng model của chính nó, và có đủ công cụ như khi bạn chat với nó ở trang Trợ lý. Trên điện thoại, khung này phủ kín màn hình, nút X đưa bạn về cuộc chat.

## Tab Kênh

Mọi nick và Page nằm ở tab **Kênh** (trước đó là mục "Kênh chưa có bot" dưới tab Bot). Bên trái có nút **Nối thêm kênh**, công tắc **Xem mọi bộ não**, rồi từng kênh với logo thật và các nick, Page của nó. Mỗi dòng ghi A.I. nào đang trực (hoặc "Chưa có A.I.", "Không dùng A.I.") và số chat Chờ bạn. Kênh có từ hai nơi trở lên thì có nút **Gắn A.I. cho nhiều trang một lúc**: tick các nơi, chọn bot, bấm Lưu lại.

Bấm một nick hay Page, bên phải hiện:

- **A.I. đang trực trang này**: một hộp chọn bot. Đổi xong mới hiện **Thôi** và **Lưu lại**; chưa bấm Lưu lại thì chưa có gì thay đổi. Chọn **Không cần A.I.** thì nơi đó chỉ ghi lại tin và không bị đếm vào số việc trên tab. Đổi bot thì các cuộc chat cũ của nơi đó cũng theo bot mới. Bot cũ hết nơi để trực thì tự tắt, và Naota báo cho bạn.
- **Thông tin**: nút cạnh hộp chọn bot. Bấm vào, thẻ tài khoản hiện lên dạng popup: trạng thái, ghi hội thoại, nhập tin cũ, sửa, xoá (như mô tả bên dưới), và **Chỉnh bot** khi đã có bot trực. Tài khoản đang lỗi thì nút có chấm đỏ. Thẻ không còn nằm trên đầu danh sách chat.
- **Nhóm và người**: mỗi cuộc chat có một công tắc **A.I. ở đây**, một câu cho biết ai đang lo, nút **Cho phép** khi có người gọi A.I. ở nhóm chưa cho phép, và nút **Mở chat**. Mọi thay đổi đều có Lấy lại. Chưa chọn A.I. trực thì công tắc mờ đi, bấm vào sẽ được nhắc chọn ở ô phía trên.

Con số trên tab Các kênh là số nơi cần bạn xử lý: tài khoản đang lỗi, hoặc chưa có bot mà bạn chưa chọn "Không dùng A.I.".

## Tab Thống kê

Bấm nút kỳ để mở bộ chọn ngày. Chọn nhanh (hôm nay, hôm qua, 7, 30, 90 ngày qua, tháng trước, đầu tuần, đầu tháng đến nay), hoặc bấm ngày bắt đầu và ngày kết thúc trên lịch rồi bấm **Áp dụng**. Naota nhớ kỳ bạn xem lần cuối. Cạnh nút kỳ còn có ô **chọn tài khoản**: chọn một nick thì cả trang chỉ tính nick đó, để nick có người gõ tay không kéo lệch phần trăm của nick chỉ có A.I. trả lời.

Trang có các phần sau:

- **Khối lợi ích** ở đầu trang: A.I. đã trả lời thay bạn bao nhiêu tin (so với kỳ trước), A.I. lo bao nhiêu phần trăm câu trả lời, **bạn được rảnh bao lâu** (ước 1 phút cho mỗi câu A.I. trả lời thay), và **bao nhiêu tin A.I. trả lời lúc bạn nghỉ** (21h đến 7h, theo múi giờ của brain).
- **Bốn ô**: Số khách được phục vụ (kèm số khách mới, tức cuộc chat riêng có tin đầu tiên trong kỳ), Câu trả lời đầu tiên sau (A.I. so với trả lời tay, lấy mức điển hình), Bạn tự đáp, Đợi bạn đáp (bấm vào là mở danh sách Chờ bạn).
- Biểu đồ **Giờ khách nhắn nhiều nhất**: 24 cột, cột giờ bạn nghỉ tô đậm, ghi rõ giờ đông nhất.
- Dưới cùng là **A.I. và trả lời tay theo tài khoản** (mỗi nick một thanh hai màu kèm phần trăm A.I. lo của riêng nick đó) và số câu A.I. trả lời theo từng bot.

"Bạn tự đáp" là tin do người thật gõ, trong Naota hay trên điện thoại của chính nick đó. Số liệu được tính từ hộp thư của Naota.

## Thẻ tài khoản kênh

Mọi tài khoản mà khách nhắn tới đều hiện thành **cùng một kiểu thẻ**, kênh nào cũng vậy: logo và tên kênh, tên tài khoản, trạng thái (đang hoạt động, đã tắt, bị lỗi kèm lý do), bot đang trực, số hội thoại và số chưa đọc, và những việc kênh đó làm được (vào được nhóm, gửi được file, trả lời từ Naota). Không kênh nào có mục riêng, kể cả Zalo. Kênh thêm sau này chỉ hiện thêm một thẻ.

Có hai loại tài khoản. Chúng khác nhau ở cách bạn có nó, không phải ở cách hiện ra.

**Tài khoản bot** (Telegram, Zalo Bot) là một token. Bấm **Nối thêm kênh**, chọn loại kênh, dán token, bấm **Kiểm tra** để Naota hỏi đúng nền tảng xem token đó là bot nào, đặt một tên dễ nhớ rồi Lưu lại. Tài khoản bot chỉ ghi vào hộp thư khi bot trực nó đang bật. Chưa có bot trực thì thẻ nói thẳng, và có nút **Tạo bot cho kênh này** mở sẵn form Tạo bot với kênh đó đã tick.

### Tài khoản bot thuộc về một brain

Trước đây mục này hiện tài khoản của **mọi** brain, vì một token Telegram là tài khoản có thật ngoài đời, không thuộc brain nào. Đúng về kỹ thuật nhưng khó dùng: đứng ở brain của mình mà nhìn một danh sách trộn lẫn thì không biết cái nào là của mình.

Giờ mỗi tài khoản có một **brain chủ**:

- **Thêm ở brain nào thì thuộc brain đó.** Mục này chỉ hiện tài khoản của brain đang mở.
- **Form tạo bot cũng chỉ cho chọn tài khoản trong brain đó**, nên không còn liên kết chéo giữa các brain.
- **Công tắc "Xem mọi bộ não"** ở đầu mục giúp tìm lại tài khoản lỡ thêm nhầm chỗ. Khi bật, mỗi thẻ tự ghi brain của nó, và mục liệt kê cả kênh đang do bot của brain khác trực (bot đó không hiện ở trang này, nên đây là chỗ duy nhất để sửa hay xoá kênh ấy). Zalo cá nhân là kết nối ở trang Kết nối dữ liệu nên không thuộc brain nào, brain nào cũng thấy.
- **Đổi chủ:** bấm **Sửa kênh**, chọn lại ở mục **Bộ não của kênh**. Lịch sử hội thoại giữ nguyên, vì nó gắn theo id tài khoản chứ không theo brain.
- **Tài khoản cũ không đoán được chủ** (lúc nâng cấp không có bot nào trực nó) thì để **chưa gán** và hiện ở **mọi** brain kèm ghi chú. Làm vậy có chủ ý: thà thấy thừa một thẻ còn hơn có một token tồn tại mà không màn hình nào hiện ra, không ai xoá hay gắn lại được. Gắn nó vào một bot là nó nhận brain của bot đó.

Zalo cá nhân (`kind: account`) không bị lọc: nó là một kết nối ở trang **Kết nối dữ liệu**, không thuộc brain nào, nên luôn hiện.

Đây là bước đầu của một hướng dài hơn: chia quyền quản lý tài khoản theo brain, rồi tới agent, skill, workflow và chatbot, để sau này làm được bản nhiều người dùng.

**Xoá một tài khoản:** bấm **Xoá kênh**. Nếu đang có bot trực nó, Naota nói rõ bot nào, ở brain nào, rồi hỏi đúng một câu: gỡ khỏi bot đó rồi xoá luôn? Đồng ý là xong trong một lần, không phải đổi brain rồi đi tìm bot để tự gỡ. Bot vẫn còn và vẫn trực các tài khoản khác của nó. Nếu đó là tài khoản **duy nhất** của bot thì Naota báo trước, và sau khi xoá sẽ tắt bot đó (bản ghi bot vẫn còn, gắn tài khoản khác vào là bật lại được). Hội thoại đã ghi vẫn nằm nguyên trong hộp thư.

**Tài khoản của chính bạn** (Zalo cá nhân) đến từ trang **Kết nối dữ liệu** (quét QR ở Zalo Agent MCP) và hiện ở đây với công tắc **Ghi hội thoại**. Bật lên thì cứ 20 giây Naota đọc tin mới qua MCP và đưa vào hộp thư. Ba điều về kênh này, nói thẳng:

- **Mặc định tắt.** Bật lên nghĩa là giữ phiên Zalo của bạn sống liên tục qua API không chính thức, tức tài khoản đăng nhập suốt ngày đêm trên máy chạy Naota. Đó là lựa chọn của bạn, không phải của Naota. Nên dùng tài khoản phụ.
- **Chỉ lưu từ lúc bật.** Không kéo lịch sử cũ về. Tin do chính bạn (hoặc nhân viên dùng chung nick) gửi từ điện thoại hiện là tin "Bạn". Với Zalo cá nhân, điều này cần bản Naota mới: bản cũ dùng naota-zalo 1.2.0, bản đó bỏ mọi tin của chính tài khoản khỏi luồng tin mới, nên tin bạn nhắn tay không bao giờ vào Hộp thư.
- **Không có bot trực.** Trả lời từ tab Tin nhắn là gửi dưới tên bạn. Muốn nick này tự trả lời khách thì tạo một Bot chuyên trách và chọn kênh Zalo cá nhân (chat riêng, nhóm, và chế độ Bot tự xét), xem [Chatbot](25-chatbot.md).

## Dữ liệu lưu ở đâu, giữ những gì

Kho nằm trong thư mục trạng thái của Naota (`customer_conversations.sqlite3`), tách khỏi kho phiên chat. **Chữ** được giữ lâu dài. Ảnh, file, tin thoại chỉ giữ loại tin và mô tả, còn file gốc thì theo hạn dọn của Naota. Tin trùng (đọc lại cùng một tin sau khi khởi động lại) không sinh thêm dòng thứ hai.

Xoá một bot **không** xoá hội thoại của nó, cũng không xoá tài khoản kênh nó trực: lịch sử khách là tài sản của bạn, còn token thì dùng lại được. Bot tạo từ trước (token nằm trong bot) tự chuyển sang mô hình tài khoản khi bạn cập nhật; token, hội thoại, nhóm được phép đều giữ nguyên.

### Script đọc tin khách

Việc định kỳ chạy một file trong `Naota/scripts` thì file đó đọc được tin khách và nhật ký bot của bộ não chứa nó. Muốn đọc cả bộ não khác, bạn tích ô **Script ở bộ não này được đọc tin khách của bộ não khác (chỉ đọc)** ở tab **Kênh**. Ô này mặc định tắt. Bỏ tích là đóng ngay, kể cả khi script đang chạy.

Script gọi `GET` tới địa chỉ trong biến `NAOTA_INBOX_URL`, kèm header `Authorization: Bearer` và giá trị của `NAOTA_INBOX_KEY`. Chìa này chỉ dùng được trên chính máy chạy Naota và hết hạn khi script chạy xong.

- `op=chats`: danh sách cuộc chat (`q`, `status`, `limit`, `offset`).
- `op=messages&id=...`: tin nhắn của một cuộc chat.
- `op=bots`: các bot. `op=bot_log&bot=...`: nhật ký trả lời của một bot.
- Thêm `brain=Tên thư mục bộ não` để đọc một bộ não khác, `brain=*` để đọc tất cả.

## Dành cho người muốn nối thêm kênh

Mọi thứ phần lõi biết về một kênh nằm trong **sổ đăng ký kênh** (`server/channels/`, mỗi kênh một file).
- Một file kênh khai: id, tên, khoá logo, loại (`bot` dùng token, `account` dùng phiên đăng nhập sẵn có, `webhook` cho nền tảng gọi ngược), năng lực (nhóm, gửi chữ, gửi file), cách lấy token.
- Kèm một bộ hàm: kiểm token và lớp long-poll (loại bot), liệt kê tài khoản và bật ghi (loại account), `gui` để trả lời từ Naota.
- Tin nhận về được đưa về khuôn chung (`channel`, `account_id`, `external_chat_id`, `sender_type`, `text`, `external_message_id`, `created_at`) rồi gọi kho.

Thêm một kênh nghĩa là thêm một file trong sổ, một dòng đăng ký, và một logo trong `icons.js`. Kho bot, bộ giám sát, API và cả hai tab tự nhận ra, không phải sửa gì khác. Các đường API:

- `GET /channels`: các loại kênh và năng lực. `GET /channels/accounts`: mọi tài khoản, cùng một khuôn.
- `POST /channels/verify-token`, `POST /channels/accounts`, `POST /channels/accounts/{id}/update`, `.../watch` (loại account), `.../delete`.
- `POST /conversations/{id}/ai-reply`: `mode=send` hoặc `draft`. Lỗi trả về `code` (`human`, `bot_off`, `no_bot`, `already_answered`, `busy`, `no_message`, `send_failed`, `engine`).
- `GET /conversations`: danh sách kèm số liệu. Lọc theo `channel`, `bot_id` (`-` là cuộc chat không có bot), `account_id`, `q`, `status` (`unread`, `need_reply`, `human`) và `chat_type` (`group`, `private`; giá trị lạ thì bộ lọc đó bị bỏ qua). Trả thêm `bot_name` và `need_reply` cho từng dòng, `facets` (số đếm cho các ô thả xuống, tính trên toàn hòm thư) và `bots` (các bot có hội thoại, kèm tên).
- `GET /conversations/{id}/messages`: lịch sử tin. `POST /conversations/{id}/reply`: trả lời qua kênh.
- `POST /conversations/{id}/read`, `POST /conversations/{id}/mode` (`ai` hoặc `human`).
- `GET /conversations/channels` và `POST /conversations/zalo/{conn_id}/watch` là tên cũ, vẫn còn giữ.

## Khi gặp trục trặc

- **Bot đang bật mà không thấy hội thoại nào**: kho chỉ ghi từ lúc kênh được nối, nên hãy nhắn thử cho bot một câu. Vẫn trống thì bấm Sổ ghi trên thẻ bot ở tab Bot.
- **Thẻ bot báo "chưa có tài khoản kênh nào"**: bot chưa trực token nào. Bấm Chỉnh, tick một tài khoản có sẵn hoặc dán token mới.
- **Gửi từ tab Tin nhắn thì báo lỗi**: câu báo lỗi là của chính nền tảng (token bị thu hồi, khách đã chặn bot, phiên Zalo hết hạn). Tin không đi thì không được ghi vào kho.
- **Zalo cá nhân báo lỗi đỏ ở tab Các kênh**: thường là phiên QR hết hạn hoặc máy thiếu Node.js 20. Vào trang Kết nối dữ liệu xem kết nối Zalo, quét QR lại nếu cần. Vòng đọc tự thử lại sau 90 giây.
- **Chuyển sang Tôi đáp mà bot vẫn trả lời một câu**: đó là lượt đã chạy dở từ trước khi bạn bấm. Từ tin sau bot im.

## Muốn nhiều hơn: gói Quản lý khách hàng (CRM)

Kho cài đặt có gói **Quản lý khách hàng (CRM)** (`naota.crm`) chạy trên chính hộp thư này. Cài xong, hỏi Naota bằng lời: "khách nào chờ hơn 2 tiếng chưa được trả lời", "chị Lan đã hỏi gì", "gắn tag VIP cho chị Lan", "tuần này bao nhiêu khách mới", "xuất danh sách khách đã hỏi giá ra Excel". Gói có kèm một trợ lý chăm sóc khách và một quy trình rà soát mỗi ngày. Gói chỉ đọc hộp thư và ghi tag, ghi chú lên khách, không gửi tin cho ai.

## Đọc thêm

- [Chatbot (Bot chuyên trách)](25-chatbot.md)
- [Kênh Zalo Bot](26-kenh-zalo-bot.md)
- [Zalo Agent MCP](12-zalo.md)
