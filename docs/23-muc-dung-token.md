# Mức dùng: token và chi phí

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/23-usage-and-cost.md)*

Trang **Lượng dùng** trả lời hai câu hỏi đi liền với nhau: *bạn đã tiêu bao nhiêu token*, và *làm sao tiêu ít hơn*. Naota tự đếm từ log thật trên máy, không xin số của nhà cung cấp. Nhờ vậy bạn thấy cả phần mà Claude hay ChatGPT không bao giờ cho xem: phần do chính Naota tự chạy nền tiêu mất.

Đầu trang là khối **Chế độ tiết kiệm token** gồm ba nút. Trước đây khối này nằm ở một trang riêng tên "Tiết kiệm" trên thanh bên. Nay gộp về đây, vì để hai chỗ thì người ta đọc hết hoá đơn mà không bao giờ thấy công tắc.

Bài này chỉ cách chọn mức tiết kiệm, cách đọc từng thẻ, đồ thị, bảng, và cách dùng trang để tìm ra thứ đang ăn hạn mức của bạn.

## Trang này cho bạn gì

Lượt trả lời nào Naota cũng thấy số token vào và ra, dù lượt đó chạy bằng engine nào (Claude Code, ChatGPT/Codex, OpenRouter, OpenAI, Anthropic). Vì vậy số trên trang được tính cùng một cách cho mọi nơi, **không cần nhà cung cấp cho xem hạn mức**.

Có hai điều cần nhớ trước khi đọc số:

- **Đây là lượng bạn ĐÃ DÙNG, không phải hạn mức CÒN LẠI của gói.** Hầu hết nhà cung cấp không cho lấy hạn mức qua API. Trang chỉ đếm những gì đã chạy qua, không biết gói của bạn còn bao nhiêu. Riêng OpenRouter là ngoại lệ (xem mục bên dưới).
- **Chi phí trên trang là số QUY ĐỔI, không phải tiền bạn đã trả.** Với gói thuê bao Claude hay ChatGPT, số đô la chỉ cho biết "nếu tính theo giá API thì việc này đáng bao nhiêu". Chỉ số của OpenRouter là tiền thật.

Trên trang có: bộ lọc 8 kỳ và 4 nhà cung cấp; các thẻ tổng có so với kỳ trước; đồ thị token theo ngày; ba biểu đồ cột tách theo nguồn tiêu, hoạt động và nhà cung cấp; hai bảng xếp hạng (model và dự án); và danh sách đề xuất tiết kiệm do Naota tự rút ra.

## Mở trang ở đâu

Mở dashboard (mặc định ở cổng 7777). Ở thanh bên trái, mở nhóm **Cấu hình** (nhóm này ghim ở đáy thanh), rồi chọn **Tuỳ chỉnh → Đã dùng bao nhiêu**.

Tab **Đã dùng bao nhiêu** có bộ lọc, số token và chi phí.

## Chế độ tiết kiệm token (khối đầu trang)

Mỗi lần bạn chat, Naota gửi kèm cho model một khối thông tin nền: Naota là ai, có công cụ gì, nhớ gì về bạn, đã nói gì trước đó. Khối này tốn tiền và ăn hạn mức. Ba nút ở đây quyết định khối đó to hay nhỏ.

- **Tắt**: chế độ Đầy đủ. Lượt nào cũng gửi hết. An toàn nhất và tốn nhất.
- **Tối ưu**: chỉ gửi phần dính tới câu vừa hỏi. Bộ nhớ được chọn lọc, skill chỉ nạp khi cần.
- **Siêu tiết kiệm**: như Tối ưu, thêm một đường tắt cho câu hỏi đơn giản không cần tra gì. **Đây là mức mặc định.**

Trên mỗi nút có ghi mức đó tiết kiệm bao nhiêu phần trăm và mỗi lượt còn bao nhiêu token. Đây là **ước lượng đo trên chính bộ não và bộ nhớ của bạn**, không phải số quảng cáo. Hai máy khác nhau sẽ ra hai số khác nhau.

Nếu bộ não đang dùng không áp được một mức nào đó, nút của mức ấy ghi rõ *"không áp cho bộ não đang dùng"*. Ví dụ đường tắt của Siêu tiết kiệm chỉ chạy trên bộ não dùng khoá API. Với gói thuê bao, mức này cho kết quả y như Tối ưu.

Khi trong 24 giờ đã có đủ lượt chạy ở cả hai chế độ, ngay dưới ba nút hiện thêm một khối số **đo thật**: token mỗi lượt khi Đầy đủ, token mỗi lượt khi tiết kiệm, và phần trăm bớt được. Khối này là số thật, không phải ước lượng.

**Đổi mức là có tác dụng ngay**, không phải khởi động lại. Thấy Naota trả lời kém đi thì bấm **Tắt**, mọi thứ trở lại như cũ ngay lập tức.

### Vì sao mặc định là Siêu tiết kiệm

Trước kia mặc định là **Tắt**, và hầu như không ai tự bật lên. Tức là đa số người dùng đang trả tiền cho mức đắt nhất mà không hề biết. Đo trên một brain mẫu: mức Tắt tốn chừng 8.900 token cố định mỗi lượt, mức Siêu tiết kiệm chừng 460.

Để mặc định như vậy là an toàn, không phải liều. Mọi đường trong mức này đều **fail-closed**: thiếu điều kiện nào thì lượt đó tự quay về chế độ Đầy đủ, không trả lời sai.

Nếu bạn **đã từng tự bấm chọn một mức**, Naota giữ chặt lựa chọn đó, không bản cập nhật nào đổi nữa, kể cả khi thứ bạn chọn là **Tắt**. Dòng chữ dưới ba nút cho biết bạn đang ở mức mặc định hay ở mức mình đã chọn.

## Dùng trang, từng bước

### Bước 1. Mở trang, chờ lần quét đầu

Vừa vào, trang hiện "Đang tính số token...". Lần đầu mở, Naota **quét lại log** rồi mới vẽ, nên nếu bạn đã dùng nhiều tháng thì có thể chậm vài giây. Các lần đổi bộ lọc sau không quét nữa mà chỉ đọc lại chỉ mục, nên rất nhanh.

Nếu trang báo "Chưa lấy được số liệu token." thì server chưa trả được dữ liệu. Xem mục Gặp trục trặc.

### Bước 2. Chọn kỳ

Hàng đầu có 8 nút kỳ: **Trong hôm nay**, **Hôm qua**, **Tuần hiện tại**, **Tuần vừa rồi**, **Tháng hiện tại**, **Tháng vừa rồi**, **3 tháng gần đây**, **Năm hiện tại**. Nút đang chọn có màu nhấn. Mở trang ra là **Tháng hiện tại**.

Kỳ nào cũng tự so với kỳ tương đương ngay trước nó. Kết quả so hiện ngay dưới thẻ "Tất cả token".

### Bước 3. Lọc theo nhà cung cấp

Bên phải dãy nút kỳ là cụm 4 nút: **Tất cả** (mặc định), **Claude Code**, **ChatGPT**, **API**. Bấm một nút để chỉ xem nguồn đó.

Bộ lọc này áp cho thẻ tổng, đồ thị và các bảng tách. Riêng phần **Gợi ý** cuối trang luôn tính trên mọi nhà cung cấp, không theo bộ lọc.

### Bước 4. Đọc các thẻ tổng

Ngay dưới bộ lọc là một hàng thẻ:

- **Tất cả token**: tổng token trong kỳ, đã tính cả token đọc-cache. Dòng dưới ghi "▲ x%" hoặc "▼ x%" kèm chữ "so kỳ trước". Kỳ trước không có số thì ghi "kỳ trước không có số để so".
- **Token/ngày**: trung bình mỗi ngày trong kỳ. Dòng dưới: "trung bình trong kỳ".
- **Cache hit**: bao nhiêu phần trăm token đầu vào là đọc lại cache. Dòng dưới: "tái dùng ngữ cảnh (cao = rẻ)".
- **Phiên trò chuyện**: số phiên có tiêu token trong kỳ. Dòng dưới: "trung bình .../phiên", tức trung bình token mỗi phiên.
- **Chi phí quy đổi**: tiền tính theo bảng giá API. Dòng dưới: "nếu tính giá API".
- **OpenRouter còn lại**: số dư thật còn lại, chỉ hiện khi đã gắn khoá OpenRouter. Dòng dưới: "tiền thật đã dùng $...".

Chú ý màu mũi tên: **▲ (tăng) màu đỏ, ▼ (giảm) màu xanh**. Ở trang này, tăng là tin xấu.

Về **Cache hit**: "Tất cả token" có cả token đọc-cache nên trông rất lớn. Cache hit cao nghĩa là phần lớn con số khổng lồ đó chỉ là đọc lại ngữ cảnh cũ, rất rẻ, chứ không phải nạp mới. Nên đọc hai thẻ này cùng lúc.

### Bước 5. Xem đồ thị token theo ngày

Mục **Token từng ngày** vẽ mỗi ngày một cột. Mỗi cột chồng ba màu theo nhà cung cấp, chú thích ở ngay dưới:

- **Claude**: màu nhấn của giao diện;
- **ChatGPT**: xanh lá;
- **API**: xanh dương.

Trục ngang ghi ngày trong tháng. Rê chuột lên cột sẽ thấy chú thích kiểu "2026-07-29: 12.3M token". Kỳ dài (3 tháng, Năm nay) thì đồ thị cuộn ngang được.

### Bước 6. Tìm chỗ đang tốn token

Dưới đồ thị có ba biểu đồ cột ngang. Đây là phần quan trọng nhất của trang:

- **Nguồn tiêu (bạn vs Naota)**: hai dòng, "Do bạn tự gõ" và "Naota (tự chạy)".
- **Việc đã chạy**: bốn dòng, "Chat", "Chạy ngầm (loop/lịch)", "Subagent", "Do bạn hỏi".
- **Provider**: "Claude Code", "ChatGPT/Codex", "API (OpenRouter...)".

Nghĩa của từng nhãn có ở mục [Nguồn tiêu và loại hoạt động](#nguồn-tiêu-và-loại-hoạt-động) bên dưới.

Tiếp theo là hai bảng xếp hạng, mỗi bảng tối đa 8 dòng:

- **Model tốn nhất**: các cột Model, Token, Thành tiền. Tên model được rút gọn cho vừa chỗ (bỏ phần đầu `claude-` hay `gpt-`, cắt bớt đuôi dài). Model không có trong bảng giá thì cột Thành tiền hiện "-".
- **Bộ não ngốn nhất**: các cột Bộ não / dự án, Token, Số phiên. "Bộ não / dự án" là tên brain khi Naota nhận ra phiên đó thuộc brain nào. Không nhận ra thì là tên thư mục làm việc.

### Bước 7. Đọc phần Gợi ý

Khi số liệu chạm ngưỡng, cuối trang hiện các thẻ đề xuất. Thẻ ⚠️ viền cam là việc nên làm. Thẻ 💡 viền xanh là gợi ý. Các ngưỡng có ở mục [Các đề xuất tiết kiệm](#các-đề-xuất-tiết-kiệm).

Không có thẻ nào nghĩa là mọi chỉ số đang bình thường, không phải lỗi.

## Tám kỳ so với gì

Mọi mốc ngày tính theo giờ Việt Nam (UTC+7).

- **Trong hôm nay**: so với hôm qua.
- **Hôm qua**: so với hôm kia.
- **Tuần hiện tại** (thứ Hai tới hôm nay): so với cùng đoạn đó của tuần trước.
- **Tuần vừa rồi** (thứ Hai tới Chủ nhật tuần trước): so với tuần trước nữa.
- **Tháng hiện tại** (mùng 1 tới hôm nay): so với cùng số ngày đầu của tháng trước.
- **Tháng vừa rồi** (trọn tháng): so với trọn tháng trước nữa.
- **3 tháng gần đây** (90 ngày gần nhất): so với 90 ngày liền trước đó.
- **Năm hiện tại** (1/1 tới hôm nay): so với 1/1 năm ngoái tới cùng ngày năm ngoái.

"Tuần hiện tại" và "Tháng hiện tại" cố ý so theo cách đó. Kỳ đang chạy dở chỉ so với **đúng đoạn tương ứng** của kỳ trước, không so với cả kỳ trọn vẹn. Nếu so cả kỳ thì cứ tới mùng 3 là trang báo giảm 90%.

## Nguồn tiêu và loại hoạt động

Đây là chỗ cho biết **cái gì đang ăn hạn mức của bạn**. Bảng thống kê của nhà cung cấp không có phần này.

**Nguồn tiêu** chia làm hai:

- **Do bạn tự gõ**: phiên bạn tự mở `claude` trong terminal, không đi qua Naota.
- **Naota (tự chạy)**: phiên do Naota khởi động qua Agent SDK. Gồm chat trên dashboard, chat qua Telegram, việc nền và workflow.

**Việc đã chạy** chia làm bốn:

- **Chat**: lượt gắn với một phiên hội thoại có thật trong lịch sử của bạn. Kể cả những mạch cũ của phiên đó, từ trước khi Naota nén hội thoại dài sang mạch mới.
- **Chạy ngầm (loop/lịch)**: lượt Naota tự chạy, không gắn với phiên hội thoại nào. Gồm việc định kỳ, nhắc hẹn, việc Kanban, tiêu hoá nguồn, tự học.
- **Subagent**: lượt của một agent con mà engine gọi ra để làm việc phụ.
- **Do bạn hỏi**: lượt của phiên bạn tự gõ, ngoài Naota.

Trước đây, cứ mỗi lần hội thoại dài được nén sang mạch mới thì mạch cũ bị tính vào Nền, làm Nền phình to giả. Đo thật: 514,6 triệu trong 722,9 triệu token gọi là "nền" thật ra là chat. Bản cũ đã nhớ mọi mạch của một hội thoại, và quét lại chỉ mục một lần để chia lại cho đúng.

Cột **Chạy ngầm (loop/lịch)** to bất thường là dấu hiệu rõ nhất cho thấy có loop chạy quá dày. Xem lại chúng ở mục **Việc lặp** của trang **Việc cần làm** ([Việc định kỳ và nhắc hẹn](08-viec-dinh-ky.md)) hoặc trang **Việc** ([Việc / Kanban](21-viec-kanban.md)).

Một giới hạn cần biết: **cách chia này chỉ đúng hẳn với Claude Code.** Với ChatGPT/Codex, Naota chưa tách được nền ra khỏi chat, nên mọi lượt đều vào "Naota (tự chạy)" và "Chat". Nhánh API cũng thế.

## Chi phí quy đổi và tiền thật

Thẻ **Chi phí quy đổi** và cột **Thành tiền** trong bảng model tính theo một bảng giá cố định đi kèm app (đô la Mỹ cho mỗi triệu token), nằm ở `server/usage_pricing.json`. Bảng đang có giá cho các dòng `claude-opus`, `claude-sonnet`, `claude-haiku`, `claude-fable`, `gpt-5`, `gpt-4o`. Model được khớp theo phần đầu tên dài nhất. **Model không có trong bảng thì chi phí tính bằng 0** và hiện dấu "-".

Vì vậy số quy đổi luôn chỉ là ước lượng, và sẽ thấp hơn thực tế nếu bạn dùng model chưa có trong bảng. Muốn sát hơn thì tự sửa file đó, rồi khởi động lại server.

**Số dư của OpenRouter** là thứ duy nhất trên trang là tiền thật. Thẻ "OpenRouter còn lại" chỉ hiện khi bạn đã lưu khoá OpenRouter ở trang **Chọn Models** (nhóm Cấu hình). Naota hỏi thẳng OpenRouter đã nạp bao nhiêu, đã dùng bao nhiêu, rồi hiện phần còn lại kèm dòng "tiền thật đã dùng $...". Không có khoá thì không có thẻ này. Nhà cung cấp khác không cho lấy số tương tự.

## Các đề xuất tiết kiệm

Danh sách này tự rút ra từ số của kỳ đang xem. Ngưỡng đặt trong `server/usage_index.py`:

- ⚠️ **Cache hit thấp (x%)**: cache hit dưới 50%, và kỳ đủ lớn (từ 200.000 token đầu vào trở lên).
- ⚠️ **Hoạt động ngầm chiếm x% token**: phần "Chạy ngầm (loop/lịch)" chiếm từ 25% tổng token.
- 💡 **Opus chiếm x% token**: các model `claude-opus` chiếm từ 50% tổng token.
- ⚠️ **Có phiên phình to (x token vào)**: một phiên nạp từ 1 triệu token đầu vào.
- ⚠️ **Token/ngày tăng x% so kỳ trước**: token mỗi ngày của kỳ này gấp từ 1,5 lần kỳ trước.

Thẻ nào cũng kèm một dòng gợi ý việc cần làm. Ví dụ cache thấp thì khuyên dùng `/compact` hoặc tách phiên, Opus nhiều thì khuyên dùng model nhẹ hơn cho việc nhẹ. Ngưỡng 200.000 token cho cảnh báo cache là để trang không kêu ầm khi bạn mới dùng vài phút.

## Công cụ hay dùng được ghim sẵn

Khi một brain nối nhiều nguồn, Naota giấu bớt công cụ và chỉ tìm ra khi cần, để câu hỏi nào cũng nhẹ. Đổi lại, công cụ bạn dùng hằng ngày cũng phải tốn thêm một vòng "tìm rồi mới gọi".

Từ bản này, Naota tự đếm xem mỗi brain gọi công cụ nào nhiều nhất và **ghim sẵn** vài cái. Mặc định tối đa 4, Naota Core tự nới lên 8 khi cần. Công cụ đã ghim được gọi thẳng, mỗi lần dùng bớt một vòng. Việc nền như loop được lợi nhiều nhất.

- Không phải cài gì. Lần đầu ghim, và mỗi lần ghim thêm, có một thông báo ở chuông.
- Công cụ lâu không dùng sẽ tự rời danh sách. Danh sách của một brain đổi nhiều nhất mỗi ngày một lần.
- Hỏi Naota "đang ghim công cụ nào" để xem. Nói "đừng ghim công cụ nữa" để tắt.
- Quyền vẫn như cũ: công cụ được ghim vẫn theo đúng mức quyền của kết nối và của việc đang chạy.

## Kết quả tool lớn: cất nguyên vẹn, model chỉ đọc phần cần

Nguồn dữ liệu hay trả về nhiều hơn mức model nên đọc. Đo trên một máy thật: mười đơn hàng POS dài từ 99.000 tới 183.000 ký tự, mười bài viết website dài 242.000. Trước đây, model chạy bằng khoá API bị cắt còn 8.000 ký tự (giữ đầu và cuối, bỏ khúc giữa), nên thấy tổng số đơn mà không thấy trọn một đơn nào. Bộ não dùng gói thuê bao thì nhận hết, và trả bằng hạn mức.

Từ bản này, hub xử lý kết quả trước khi đưa model đọc, giống nhau cho mọi bộ não:

- **Lỗi và kết quả nhỏ**: đưa nguyên văn.
- **Kết quả vừa**: chỉ bỏ khoảng thụt dòng, không mất trường nào. Lớn hơn chút nữa mà viết tên cột một lần là đủ chỗ thì mọi bản ghi được đưa ở dạng bảng.
- **Kết quả lớn**: cất nguyên vẹn (có mã hoá, tự xoá sau 24 giờ). Model nhận bản gọn gồm tổng số, tên các trường, vài bản ghi trọn vẹn và một mã tham chiếu.
- **Đọc lại hay tính toán**: dùng tool `naota_query` để chọn trường, lật trang, hoặc chạy một câu SQL chỉ đọc trên toàn bộ bản ghi. Tool này cũng tự lật nhiều trang của một tool đọc rồi tính, nên báo cáo cả tháng không phải đi qua ngữ cảnh nữa.

Kèm theo có ba tính năng:

- **Trinh sát (`naota_scout`).** Model chính có thể giao việc đọc nhiều nguồn cho **model chạy ngầm** bạn đã chọn ở trang Chọn Models. Trinh sát chỉ được đọc, và chỉ có kết luận quay về khung chat. Trinh sát không chạy được thì model chính tự làm như trước.
- **Chạy code đọc dữ liệu (`naota_code`).** Model viết một đoạn Python ngắn, gọi nối tiếp nhiều tool đọc (lật trang, tra chi tiết từng đơn, ghép hai nguồn), tự tính, rồi chỉ in ra kết quả. Dữ liệu thô không đi qua khung chat. Đoạn code chạy trong một tiến trình riêng: không có khoá, không đọc file, không ra mạng, và chỉ gọi được tool đọc rõ ràng.
- **Công thức cho việc định kỳ.** Một việc đã chạy giống hệt nhau hai lần ở hai ngày khác nhau thì lần sau Naota tự lấy sẵn dữ liệu trước khi model bắt đầu. Naota chỉ làm thế khi mọi cách hiểu ngày tháng đều ra cùng một kết quả trong hôm đó, còn không thì chạy như cũ. Chỉ lệnh đọc rõ ràng mới được lặp lại. Việc nào dùng kỳ không ở dạng `YYYY-MM-DD` (tháng `2026-11`, số tuần, `01/11/2026`) thì không bao giờ được ghi thành công thức. Đã có dữ liệu lấy sẵn mà model vẫn phải tự gọi lại nguồn thì sau hai lần, công thức bị bỏ. Mỗi công thức là một file trong `<brain>/Naota/recipes/`, xoá file là Naota quên.

Trong một lượt dài còn hai cách bớt nữa, model không mất gì:

- **Kết quả lặp lại.** Model gọi lại đúng công cụ, đúng tham số, mà kết quả y hệt lần trước (đọc lại một file, liệt kê lại cùng dữ liệu) thì chỉ nhận một dòng trỏ về bản đã có, không phải cả khối chữ lần nữa. Công cụ vẫn chạy lại thật, nên dữ liệu đã đổi thì model nhận bản mới đầy đủ. Khi lượt dài tới mức Naota phải rút gọn kết quả cũ, nội dung đầy đủ được đặt lại vào chỗ trỏ mới nhất. Với Claude Code và Codex, Naota không thấy hội thoại của chúng, nên làm việc này ở cổng hub, cho công cụ và nguồn kết nối của Naota. Model hỏi lại ngay sau một dòng trỏ thì nhận bản đầy đủ. Khi chúng nén hội thoại thì Naota quên sổ của lượt đó. Việc đọc lại một file chưa đổi thì Claude Code tự lo.
- **JSON gọn.** Kết quả là JSON có thụt dòng, hoặc chữ Việt bị viết thành dạng `\u1ec7`, được viết lại cho gọn mà nội dung giữ nguyên. Kết quả đọc file, terminal, trang web và skill thì giữ nguyên từng ký tự, vì model có thể cần chép y nguyên để sửa.

Skill dài kiểu "thực đơn", mỗi yêu cầu chỉ cần một phần (như `naota-builder`: agent HOẶC loop HOẶC plugin), được nạp **có chọn lọc**. Trước khi nạp, Naota tự chọn phần cần: chấm điểm từng mục theo câu yêu cầu ở bất kỳ ngôn ngữ nào (chữ Latin, Nga, Ả Rập, Hindi, Trung, Nhật, Hàn, Thái...). Naota luôn kèm các mục luật và quy trình, kèm cả phần mà phần được chọn dặn phải tạo trước (workflow kéo theo mẫu agent), và liệt kê phần còn lại để model lấy thêm bằng một lệnh. Không chắc thì nạp cả skill như cũ. Skill viết thành một quy trình liền mạch thì luôn nạp đủ, vì một yêu cầu chung cần mọi phần của nó. Naota học dần từ cách dùng: mục nào model hay phải lấy thêm thì lần sau nạp sẵn. Tính năng đang bật thử cho khoảng 10% phiên chat của chủ, và tắt theo mức **Tắt**. Xem biến `NAOTA_SKILL_SECTIONS` ở [Cấu hình .env](16-cau-hinh-env.md).

Việc chạy nền (việc Kanban, việc lặp, nhắc hẹn có làm việc) trên bộ não dùng **khoá API** mang **bộ luật việc nền ngắn** thay cho toàn bộ CLAUDE.md. Nhờ vậy phần cố định gửi đi ở mỗi lần gọi công cụ bớt chừng 60%. Bộ luật ngắn vẫn giữ mọi luật về hành động: làm đúng việc trong mức quyền, không bịa số, báo kết quả về đúng người giao, không hứa suông, không tự tạo thêm việc, plugin mới luôn tắt. Gói thuê bao (Claude Code, ChatGPT, Grok, Antigravity) vẫn mang bộ luật đầy đủ, vì gói không tính tiền theo token. Tính năng đang bật thử cho khoảng 10% việc chạy nền, và tắt theo mức **Tắt**. Xem biến `NAOTA_BG_LEAN_PROMPT` ở [Cấu hình .env](16-cau-hinh-env.md).

Mục **Gợi ý** cuối trang có một dòng cho biết trong 7 ngày qua, kết quả tool đã được giữ ngoài hội thoại bao nhiêu phần trăm, tính cả hai cách trên. Muốn tắt thì chọn mức tiết kiệm **Tắt**, hoặc xem các biến `NAOTA_TOOL_RESULT_*`, `NAOTA_RESULT_REPEAT_REFS`, `NAOTA_SCOUT`, `NAOTA_RECIPES` ở [Cấu hình .env](16-cau-hinh-env.md).

## Số liệu lấy từ đâu

Naota không gọi API thống kê nào của nhà cung cấp. Nó **đọc lại log thô ngay trên máy bạn**, rồi tự dựng chỉ mục:

- **Log Claude Code** ở `~/.claude/projects/**/*.jsonl`: ra cột Claude, có đủ cache, có phân loại chat, nền, subagent.
- **Log Codex** ở `~/.codex/sessions/**/rollout-*.jsonl`: ra cột ChatGPT, mỗi file là một phiên.
- **Nhật ký nội bộ** `usage-events.jsonl` trong thư mục state: ra cột API, và là nguồn dự phòng cho Claude và ChatGPT.
- **Kho phiên hội thoại** `conversations.db` trong thư mục state: dùng để biết lượt nào là chat thật, lượt nào là chạy nền.

Tất cả gộp vào một cơ sở dữ liệu SQLite tên `usage_index.db`, cũng ở thư mục state. Thư mục này đặt bằng biến `NAOTA_STATE_DIR`, xem [Cấu hình .env](16-cau-hinh-env.md).

Naota **quét tăng dần**: file nào chưa đổi kích thước và giờ sửa thì bỏ qua hẳn. Vì thế lần quét đầu chậm, các lần sau rất nhanh, kể cả khi có hàng nghìn file log.

Nhánh API không có log thô để đọc, nên chỉ có số **từ lúc bạn lên bản có tính năng này**. Claude và Codex thì có lịch sử từ ngày bạn bắt đầu dùng, vì log của chúng vốn đã nằm sẵn trên máy.

Nếu bản cài không đọc được log thô (hay gặp nhất là bản Docker trên VPS, vì thư mục `~/.claude` của bạn không có trong container), Naota dựng số từ nhật ký nội bộ. Nhờ vậy trang vẫn có số, không còn báo 0 như trước. Ngày nào có cả hai nguồn thì lấy log thô, không đếm trùng. Cách nhận ra: trong bảng "Bộ não ngốn nhất", dòng tên `(events)` là dòng dựng từ nhật ký nội bộ, dòng `(api)` là lượt chạy qua provider API.

## Bạn thấy gì trên trang, nghĩa là gì

- **8 nút kỳ** (**Trong hôm nay** tới **Năm hiện tại**): đổi kỳ đang xem. Nút sáng màu là kỳ đang chọn.
- **Cụm Tất cả / Claude Code / ChatGPT / API**: lọc theo nhà cung cấp.
- **↻ Tải lại**: quét lại log rồi vẽ lại. Lúc đang chạy, nút đổi thành "Đang đếm...".
- "Đang tính số token...": đang tải lần đầu.
- "Chưa lấy được số liệu token.": không gọi được server.
- "Chưa có số liệu nào.": ô đó không có số trong kỳ đang chọn.
- "kỳ trước không có số để so": kỳ trước bằng 0 nên không tính được phần trăm.
- ▲ đỏ hoặc ▼ xanh: tăng hoặc giảm so với kỳ trước.
- Thẻ ⚠️ viền cam: đề xuất mức cảnh báo.
- Thẻ 💡 viền xanh: đề xuất mức gợi ý.

## Mẹo dùng

- Xem **Tháng hiện tại** trước để thấy xu hướng, rồi mới bấm **Trong hôm nay** để soi một ngày. Làm ngược lại dễ hoảng, vì một ngày lẻ lúc nào trông cũng bất thường.
- Nghi loop chạy quá dày thì lọc **Claude Code**, rồi nhìn dòng "Chạy ngầm (loop/lịch)" ở mục Việc đã chạy. Đây là con số duy nhất nói thẳng Naota tự tiêu bao nhiêu khi bạn không ngồi trước máy.
- Cache hit thấp mà tổng token cao thì lỗi nằm ở phiên quá dài, không phải ở số lượt chat. Tách phiên là cách rẻ nhất để hạ số.
- Dùng nhiều brain thì bảng "Bộ não ngốn nhất" cho biết nhanh brain nào tốn nhất.
- Chỉ bấm **↻ Tải lại** khi vừa chạy xong một việc lớn và muốn thấy số ngay. Bình thường, mở trang là đã tự quét.

## Gặp trục trặc

- **Trang toàn số 0.** Thường là bản cài không đọc được log thô, hay gặp nhất trên Docker hoặc VPS, vì thư mục `~/.claude` và `~/.codex` của bạn không có trong container. Bản mới lấy nhật ký nội bộ làm nguồn dự phòng nên vẫn ra số, nhưng chỉ tính từ lúc bạn nâng cấp. Đã nâng cấp mà vẫn 0 nghĩa là từ đó tới giờ chưa có lượt chat nào được ghi. Chat vài câu rồi bấm **↻ Tải lại**.
- **Số thấp hơn nhiều so với cảm giác.** Xem bạn có đang lọc một nhà cung cấp không, và đang chọn kỳ nào. Ngoài ra, "Do bạn tự gõ" chỉ đếm được khi bạn chạy Claude Code trên **cùng máy** với Naota.
- **Đã gắn khoá Google Gemini mà cột API không đổi.** Lượt Gemini có ghi vào nhật ký nội bộ, nhưng bộ dựng chỉ mục hiện chỉ đưa OpenRouter, OpenAI và Anthropic vào cột API. Phần Gemini chưa lên đồ thị này.
- **Không thấy thẻ "OpenRouter còn lại".** Thẻ chỉ hiện khi Cài đặt model có khoá OpenRouter và OpenRouter trả lời được. Vào trang **Chọn Models** (nhóm Cấu hình) để kiểm khoá, xem [Models & engine](10-models-va-engine.md).
- **Trang hiện bảng đơn giản kiểu "Trong hôm nay / Cộng dồn tới giờ", không có bộ lọc kỳ.** Đó là giao diện dự phòng, hiện ra khi tệp giao diện mới chưa nạp được. Tải lại trang, cần thì xoá cache trình duyệt.
- **Chi phí quy đổi hiện "-" cho model đang dùng.** Model đó chưa có trong bảng giá `server/usage_pricing.json`. Bảng này sửa tay: thêm dòng cho model của bạn rồi khởi động lại server.
- **Vừa nâng cấp Naota mà trang chưa đổi gì.** Trang có phần chạy ở backend, nên cập nhật xong phải **khởi động lại server** rồi mới tải lại trang.

## Đọc thêm

- [Models & engine](10-models-va-engine.md): đổi model, gắn khoá OpenRouter, biết mỗi engine ghi số vào đâu.
- [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md): chỗ tắt bớt loop khi dòng "Chạy ngầm (loop/lịch)" quá to.
- [Việc / Kanban](21-viec-kanban.md): việc chạy nền cũng tính vào phần "Naota (tự chạy)".
- [Cấu hình .env](16-cau-hinh-env.md): biến `NAOTA_STATE_DIR` quyết định chỉ mục token nằm ở đâu.
- [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md): các lỗi chung của dashboard.
