# Việc (Kanban): giao mục tiêu cho AI tự làm ở nền

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/21-kanban-work.md)*

Trang **Việc cần làm** (tab **Việc của Naota**) là nơi bạn giao một mục tiêu ("goal") rồi để Naota tự làm ở nền. Bạn không phải ngồi canh khung chat. Bạn chỉ viết một câu nói việc cần xong. AI tự viết lại thành đặc tả, tự chọn loại worker, tự nhận việc và chạy. Xong việc, kết quả được gửi về đúng người đã giao.

Điều hay bị hiểu nhầm nhất: đây **không phải bảng Trello kéo thả**. Bạn không kéo thẻ, cũng không bấm chạy từng thẻ. Màn hình này để **theo dõi hàng đợi và xử lý chỗ vướng**. Phần chạy là việc của dispatcher (bộ điều phối).

## Một việc đi qua những bước nào

Naota coi hàng đợi việc là nơi AI làm việc. Mỗi việc đi qua các bước sau:

1. **Bạn giao goal.** Giao ở trang Việc cần làm, nói trong chat, hoặc nhận đề xuất từ trang Ghi nhớ.
2. **AI viết đặc tả (triage).** Model nền chạy một lượt ngắn, đọc goal thô rồi trả về JSON gồm:
   - ý định (intent) viết rõ ràng;
   - một **capability**: `files`, `research`, `mcp-read`, `code`, `external-write` hoặc `image`;
   - một **execution_mode**: `suggest`, `auto` hoặc `full`;
   - danh sách **điều kiện hoàn thành**.

   Bước này không làm gì thật cả.
3. **Vào hàng đợi.** Việc chuyển sang trạng thái sẵn sàng và chờ tới lượt.
4. **Dispatcher nhận việc (claim).** Mỗi việc chỉ do đúng một worker giữ, khoá bằng transaction trong SQLite. Worker giữ việc tối đa 90 giây mỗi lần, và cứ 20 giây phải báo "còn sống" một lần.
5. **Worker làm việc.** Một tiến trình AI không màn hình làm việc trong brain, tự kiểm kết quả rồi viết báo cáo ngắn.
6. **Nghiệm thu.** Một lượt AI khác, chỉ được đọc, so báo cáo của worker với từng điều kiện hoàn thành. Nó mở đúng file, đúng ảnh mà điều kiện nhắc tới để xem.
   - Chưa đạt thì việc dừng lại chờ bạn, kèm lý do "Chưa đạt điều kiện hoàn thành: ...". Việc không sang Hoàn thành.
   - Việc không có điều kiện nào thì chỉ bị chặn khi chính worker mở đầu báo cáo bằng câu kiểu "chưa xong", "không chạy được".
   - Nếu lượt nghiệm thu không chạy được (engine lỗi), việc vẫn được tính là hoàn thành nhưng có ghi rõ là chưa nghiệm thu. Lý do: chạy lại cả việc (có khi đã gửi tin, đã đăng bài) chỉ vì bước kiểm rẻ tiền bị hỏng còn tệ hơn.
7. **Kết thúc.** Việc hoàn thành, hoặc dừng lại chờ bạn: thiếu thông tin, thiếu quyền, chưa qua nghiệm thu, hoặc bạn đã tick ô duyệt kết quả.

Worker dùng chung **engine nền** với các tính năng chạy ngầm khác. Vì vậy Claude Code, ChatGPT/Codex và các provider API (OpenRouter, OpenAI, Anthropic, Google Gemini) đều chạy được hàng đợi này. Xem [Models & engine](10-models-va-engine.md).

Có ba thứ tên na ná nhau, đừng nhầm:

- **Việc của Naota** (trang này): hàng đợi việc làm MỘT LẦN, AI tự chạy ở nền.
- **Việc lặp** (mục trong trang **Việc cần làm**): loop chạy lặp theo chu kỳ, và nhắc hẹn theo giờ. Xem [Việc định kỳ và nhắc hẹn](08-viec-dinh-ky.md).
- **Ô `- [ ]` trong note**: việc bạn tự tay tick trong file markdown. Xem [Task & Dataview trong note](19-task-va-dataview.md).

## Mở trang ở đâu

Ở thanh bên trái, bấm mục **Việc cần làm** (dòng phụ "Việc Naota làm và việc của bạn"), rồi mở tab **Việc của Naota**.

Bảng thuộc về **brain đang chọn** ở đầu dashboard. Mỗi brain có hàng đợi riêng, đổi brain là đổi bảng.

Ngay dưới tiêu đề có một chấm tròn và một dòng chữ nói về dispatcher:

- "Dispatcher đang chạy · tối đa 2 worker", chấm sáng: tiến trình điều phối của server đang sống.
- "Dispatcher chưa chạy", chấm tối: tiến trình điều phối chưa khởi động.

Cần nhớ: dòng này chỉ cho biết tiến trình có sống hay không. Nó **không** cho biết bảng của brain này có được tự chạy hay không. Chuyện đó do **Chế độ dispatcher** ngay bên dưới quyết định.

## Dùng từng bước

### Bước 1. Chọn chế độ dispatcher

Khối **Chế độ dispatcher** có 3 nút:

- **Tắt**: mặc định của bảng mới. AI không tự nhận việc nào.
- **Quan sát**: AI cũng không tự nhận việc. Dùng khi bạn muốn xếp việc vào hàng đợi trước, rồi tự bấm cho chạy.
- **AI tự vận hành**: dispatcher tự quét hàng đợi và tự chạy việc.

Chỉ có **AI tự vận hành** mới làm việc tự chạy. Với hai chế độ kia, dispatcher đứng yên với brain này. Nút **Tạm dừng AI** thì làm hai việc một lúc: đặt chế độ về **Tắt**, và huỷ mọi worker đang chạy của brain hiện tại.

Đổi chế độ là có hiệu lực ngay, không phải khởi động lại.

### Bước 2. Giao một goal

Bấm **+ Giao goal** ở góc phải để mở form. Bấm lần nữa để đóng. Form có các ô:

- **Goal**: một câu ngắn nói rõ việc cần xong. Ô nhập có sẵn ví dụ: "Phân tích sản phẩm bán chạy tuần này và soạn 3 bài đăng". Để trống thì Naota báo "Nhập tiêu đề".
- **Ngữ cảnh và đầu ra mong muốn**: ô nhiều dòng, viết tự nhiên được. Nói rõ ở đây bạn muốn nhận gì: file gì, để ở đâu, dài bao nhiêu, số liệu lấy từ đâu. Để trống thì Naota dùng luôn nội dung ô Goal.
- **Route**: để **AI tự chọn worker** (mặc định) thì AI tự quyết. Chọn một mục **Workflow: `<tên>`** thì việc buộc phải chạy qua đúng workflow đó. Danh sách workflow lấy từ brain đang chọn, xem [Agents & Workflows](07-agents-va-workflows.md).
- **Ưu tiên**: **🔺 Cao**, **🔼 Vừa** (mặc định), **🔽 Thấp**. Khi hàng đợi đông, việc ưu tiên cao được nhận trước.
- **Ngoại lệ**: ô tick **Làm xong thì duyệt kết quả**. Ô này KHÔNG bắt bạn duyệt trước khi chạy: tới lượt là việc vẫn chạy. Tick ô này thì làm xong việc không tự đóng, mà dừng ở trạng thái "Chờ duyệt kết quả" để bạn đọc rồi mới chốt.

Bấm **Giao cho AI** để tạo việc, hoặc **Huỷ** để đóng form.

Naota chống tạo trùng: nếu trên bảng đang có một việc chưa kết thúc mang cùng tiêu đề (so sau khi bỏ dấu và bỏ ký tự đặc biệt), Naota trả lại việc cũ chứ không tạo bản sao.

### Bước 3. Đọc bảng

Hàng số liệu (KPI) có 4 ô:

- **Worker đang chạy**: số worker đang thật sự chạy cho brain này.
- **Đang chờ**: tổng số việc đang chờ đặc tả, chờ việc khác xong, hoặc chờ tới lượt.
- **Cần anh xử lý**: việc bị chặn cộng việc chờ bạn duyệt.
- **Hoàn thành 24h**: số việc đã hoàn thành trong 24 giờ qua.

Bên dưới có 4 khung:

- **Đang hoạt động** (nhãn phụ "N worker"): việc đang chạy ngay lúc này.
- **Hàng đợi AI** (nhãn phụ "N task"): việc chờ đặc tả, chờ việc khác hoặc chờ tới lượt.
- **Cần anh xử lý** (nhãn phụ "N ngoại lệ"): việc bị chặn và việc chờ duyệt. Khung trống thì hiện "Không có ngoại lệ. AI đang tự vận hành bình thường."
- **Lịch sử gần đây** (nhãn phụ "24 giờ và mới nhất"): việc đã hoàn thành và đã huỷ, nhiều nhất 20 thẻ.

Khung nào chưa có gì thì ghi "Chưa có task."

Mỗi thẻ việc có, từ trên xuống:

1. biểu tượng ưu tiên và tiêu đề, viên trạng thái ở góc phải;
2. dòng phụ: capability, "attempt 1/3", lần đổi gần nhất kiểu "vừa xong" / "12 phút" / "3 giờ";
3. lý do bị chặn (chữ cam), hoặc 240 ký tự đầu của kết quả;
4. hàng nút thao tác.

Bảng tự làm mới 3 giây một lần. Bạn không cần bấm gì để thấy việc chạy tới đâu.

### Bước 4. Xem chi tiết một việc

Bấm vào thân thẻ, một ngăn chi tiết trượt ra từ cạnh màn hình. Trong ngăn có:

- Nội dung intent đầy đủ. Đây là bản AI đã viết lại, không phải câu thô ban đầu.
- Dòng thông tin: trạng thái, capability, "mode `<suggest|auto|full>`", "ưu tiên `<1|2|3>`".
- Hàng nút thao tác, giống trên thẻ.
- **Lý do bị chặn**, nếu có.
- **Kết quả** đầy đủ, nếu có.
- **Lần chạy (N)**: mỗi lần một worker cầm việc, kèm trạng thái và giờ bắt đầu. Có lỗi thì hiện lỗi.
- **Nhật ký lifecycle**: mọi sự kiện của việc, ví dụ `created`, `claimed`, `specified`, `retry_scheduled`, `blocked`, `completed`, `operator_move`, `auto_archive`.

Đóng ngăn bằng nút **×** ở góc trên, phím **Esc**, hoặc bấm ra vùng nền tối.

### Bước 5. Xử lý chỗ vướng

Tuỳ trạng thái, thẻ và ngăn chi tiết hiện các nút sau:

- **✓ Duyệt kết quả**: hiện khi việc đang chờ duyệt. Bấm là chốt việc hoàn thành.
- **Gửi câu trả lời**: hiện khi việc đang dừng để hỏi bạn (có ô trả lời). Việc quay lại hàng đợi và chạy tiếp với câu trả lời của bạn.
- **↻ Thử lại**: hiện khi việc bị chặn hoặc chờ duyệt (trừ việc đang hỏi). Đẩy việc về hàng đợi để chạy lại.
- **Dừng task**: hiện khi việc đang chạy. Huỷ worker đang chạy.
- **Xóa khỏi bảng**: hiện với mọi việc không đang chạy. Việc được cất vào lưu trữ: rời khỏi bảng nhưng lịch sử vẫn còn.

**Xóa khỏi bảng** hỏi lại trước: "Xóa task này khỏi bảng? Task sẽ được lưu trữ để không mất lịch sử." Việc đang chạy thì phải **Dừng task** trước mới xoá được. Nếu thao tác không thành, Naota hiện nguyên văn lỗi từ server, hoặc "Không thể cập nhật task".

### Khi việc dừng lại để hỏi bạn

Có chỗ chỉ bạn mới biết: gửi cho khách nào, giá đã gồm VAT chưa, đăng lúc mấy giờ. Gặp chỗ đó, worker không đoán bừa mà dừng lại hỏi đúng một câu. Câu hỏi được gửi về khung chat nơi bạn giao việc (kể cả Telegram, Zalo), và nằm trên thẻ việc ở khu **Cần bạn xử lý**.

Bạn trả lời ở chỗ nào cũng được, kết quả như nhau:

- Gõ vào ô ngay dưới câu hỏi trong khung chat web, rồi bấm **Gửi đi**.
- Gõ vào ô trả lời trên thẻ việc ở trang Việc cần làm, rồi bấm **Gửi câu trả lời**.
- Nhắn bình thường trong chat (Telegram, Zalo cũng được), nói rõ là trả lời cho việc nào. Naota tự chuyển câu trả lời vào đúng việc.

Trả lời xong, việc tự về hàng đợi và chạy tiếp. Lần chạy sau đọc được câu hỏi, câu trả lời của bạn, và phần lần trước đã làm xong. Nó không làm lại từ đầu và không hỏi lại câu đã hỏi. Một lần hỏi và trả lời **không** bị tính thêm lượt thử. Việc nào hỏi nhiều lần thì ngăn chi tiết có mục **Hỏi đáp với bạn**, ghi đủ từng lượt.

### Chạy lại mà không gửi trùng

Việc nền có thể phải chạy lại: lỗi tạm thì tự thử lại, máy chủ khởi động lại giữa chừng thì việc về hàng đợi, hoặc bạn bấm Thử lại. Trước kia mỗi lần chạy lại là làm lại từ đầu, nên một tin Zalo, một bài đăng hay một đơn hàng có thể đi ra ngoài hai lần.

Giờ Naota ghi sổ mọi thao tác ra ngoài của một việc (gửi tin, đăng bài, tạo đơn qua kết nối hoặc plugin), theo đúng việc, đúng tool, đúng nội dung:

- **Lần trước đã làm xong:** lần chạy lại bỏ qua thao tác đó. Worker nhận lại kết quả cũ và làm tiếp phần còn lại.
- **Không chắc đã tới nơi chưa** (máy chủ dừng hoặc mất mạng đúng lúc đang gửi): Naota không tự gửi lại. Việc dừng lại hỏi bạn, nói rõ là thao tác nào. Bạn trả lời **"đã gửi"** thì Naota bỏ qua. Trả lời **"chưa gửi"** thì Naota làm lại đúng một lần. Câu trả lời nào không mở đầu bằng "chưa" hay "gửi lại" đều được hiểu là đã gửi, để không bao giờ gửi trùng cho khách.
- **Dịch vụ báo lỗi rõ ràng** (sai mã người nhận, hết quyền): coi như chưa gửi, lần sau được thử lại.

Chat thường không bị ảnh hưởng. Sổ này chỉ dùng cho việc nền trên bảng Việc.

Giới hạn: sổ nằm ở hub của Naota, nên chỉ ghi được thao tác đi qua hub. Kết nối gắn với tài khoản Claude (Gmail, Drive trên claude.ai) và lệnh shell của engine không đi qua hub, nên không được ghi. Grok Build và Antigravity CLI chưa đưa được mã việc tới hub, nên việc chạy trên hai engine này chưa có lớp bảo vệ này.

## Các trạng thái của một việc

Chữ trên viên trạng thái, kèm tên trạng thái trong máy và ý nghĩa:

- **AI đang đặc tả** (`triage`): việc mới, đang chờ hoặc đang được AI viết lại thành đặc tả chạy được.
- **Chờ phụ thuộc** (`todo`): việc phải chờ các việc nó phụ thuộc làm xong.
- **Trong hàng đợi** (`ready`): đã có đặc tả, đang chờ tới lượt một worker nhận.
- **Đang làm** (`running`): một worker đang giữ việc và làm.
- **Chờ bạn duyệt kết quả** (`review`): làm xong rồi, đang chờ bạn đọc và duyệt.
- **Cần xử lý** (`blocked`): bị chặn vì thiếu thông tin, thiếu quyền, hoặc lỗi mà đã hết lượt thử lại.
- **Hoàn thành** (`done`): xong hẳn.
- **Đã huỷ** (`cancelled`): bạn dừng, hoặc worker bị huỷ giữa chừng.
- Không hiện trên bảng (`archived`): đã cất vào lưu trữ, do bạn bấm Xóa khỏi bảng, hoặc tự dọn sau 3 ngày kể từ lúc kết thúc.

Vài điều nên biết về đường đi:

- Bước đặc tả **không** bị tính là một lượt thử. Lượt thử được trả lại, để bước làm việc có đủ 3 lần.
- Lỗi tạm thời (timeout, rate limit, 429, mất mạng, engine bận) thì việc **tự** quay về hàng đợi, tối đa 3 lần, kèm sự kiện `retry_scheduled`. Hết lượt mới sang "Cần xử lý".
- Worker chết giữa chừng mà không kịp báo sống thì việc được thu về hàng đợi với sự kiện `reclaimed`. Việc không bị treo mãi ở "Đang chạy".
- Worker thấy thiếu một quyết định hay một dữ liệu thì trả về kết quả bắt đầu bằng `[[NEEDS_INPUT]]`, kèm đúng một câu hỏi. Việc sang "Cần xử lý" và chờ bạn trả lời (xem "Khi việc dừng lại để hỏi bạn" ở trên).

## Các nút trên đầu trang

- **+ Giao goal**: mở hoặc đóng form giao việc.
- **Chạy nhịp ngay**: bắt dispatcher nhận và chạy ngay một việc đang sẵn sàng của brain này. Chạy được cả khi chế độ là Tắt hay Quan sát. Không có việc nào sẵn sàng thì không có gì xảy ra.
- **↻**: tải lại bảng ngay, không chờ nhịp 3 giây.
- **Tạm dừng AI**: đặt chế độ về **Tắt** và huỷ mọi worker đang chạy của brain này.

## Worker nền làm được gì, không làm được gì

Worker là một phiên AI **không màn hình**. Nó không hỏi bạn giữa chừng (trừ câu hỏi `[[NEEDS_INPUT]]` ở trên), không có trình duyệt đã đăng nhập, không có tay bạn để bấm nút. Nó chỉ có bộ công cụ theo capability mà bước đặc tả đã chọn:

| Capability | Được dùng | Bị chặn |
| --- | --- | --- |
| `files` | Đọc, ghi, sắp xếp file trong brain | Bash, tìm web |
| `research` | Công cụ file, cộng đọc web và tìm web | Bash |
| `mcp-read` | Công cụ file, cộng đọc dữ liệu thật qua các kết nối MCP | Bash, tìm web |
| `code` | Công cụ file, cộng Bash (sửa và chạy thử code) | Đọc web, tìm web |
| `external-write` | Công cụ file, cộng MCP, theo luật ngay dưới đây | Bash, tìm web |
| `image` | Công cụ file, cộng ĐÚNG hai tool ảnh: tạo ảnh (`naota_generate_image`) và xem ảnh (`naota_describe_image`) | Bash, web, mọi kết nối khác |

`image` có để việc làm ảnh chạy được mà không phải mở Toàn quyền (Toàn quyền mở cả đăng bài, gửi tin). Hai tool ảnh thuộc mức ghi nháp, nên việc ở mức `suggest` vẫn không tạo được ảnh.

Luật quan trọng nhất: việc thuộc `external-write` (gửi tin, đăng bài, tạo đơn, tạo lịch, sửa thứ gì đó ở bên ngoài) **chỉ chạy khi execution_mode là `full`**. Không đủ quyền thì việc bị chặn ngay, kèm lý do "Task cần hành động ra ngoài. Chỉ worker mode=full mới được thực thi."

Mức của việc lấy từ lúc giao. Việc **tạo ở trang này** ở mức `auto`. Việc **giao bằng lời trong chat** ở mức `full`, trừ khi bạn nói muốn nhẹ hơn ("chỉ viết nháp", "chỉ đọc rồi gợi ý").

Với việc không ở mức `full`, bước đặc tả không tự cho mình quyền đó. Nó chỉ giữ `full` khi chính câu bạn viết trong goal nói rõ là cho tự làm, bằng những cụm như "toàn quyền", "tự gửi", "tự đăng", "không cần hỏi". Không thấy câu cho phép thì nó hạ xuống `auto`, và lõi hệ thống sẽ chặn lại.

Tóm lại: việc tạo ở trang này mặc định **không** tự tiêu tiền, không tự gửi tin, không tự đăng bài; Naota dừng lại và hỏi bạn. Việc bạn giao trong chat thì **làm thật luôn**, y như khi bạn bảo Naota làm ngay trong chat. Chưa muốn vậy thì nói rõ lúc giao.

Worker cũng không thấy repo mã nguồn nằm ngoài brain, và không làm được việc cần chính chủ đăng nhập (cookie, OTP, quét mã QR, đổi mật khẩu).

## Chạy một workflow qua hàng đợi

Giao việc với `route` là `wf:<slug>` thì việc chạy ĐÚNG workflow đó, mỗi bước do agent của workflow làm. Trong khung chat, Naota đặt route này bằng tool `naota_task`. Nếu slug không có thật, tool từ chối và liệt kê các workflow đang có. Chỉ ghi tên workflow vào mô tả việc thì KHÔNG chạy workflow: một worker chung sẽ làm hết, và tool cảnh báo ngay khi thấy chuyện đó.

Workflow đang tắt (`status: off`) thì không chạy nền. Việc dừng chờ bạn, kèm lý do workflow đang tắt. Bước nào sửa đủ số lần cho phép mà vẫn trượt kiểm chứng thì workflow dừng ở bước đó và việc chờ bạn. Các bước sau không chạy.

Nếu một việc bị chặn mà có việc khác đang chờ nó (giao kèm `deps`), tin báo kể tên các việc đang chờ. Chúng nằm ở cột chờ cho tới khi việc này xong.

## Nhận kết quả: về đúng chỗ bạn giao việc

Mỗi việc kết thúc (hoàn thành, chờ duyệt, hoặc bị chặn) đều **tự gửi một tin báo** về đúng kênh đã giao nó. Tin ngắn gọn, kiểu:

- `✅ Việc '<tiêu đề>' đã hoàn thành.`, kèm vài dòng đầu của kết quả;
- `✅ Việc '<tiêu đề>' đã làm xong, chờ bạn duyệt kết quả.`;
- `⚠ Việc '<tiêu đề>' bị chặn, cần anh xem.`, kèm dòng `Lý do: ...`.

Tin nào cũng kết thúc bằng "Xem chi tiết ở trang Việc.", vì chi tiết đầy đủ nằm ở trang này, không nhồi vào tin nhắn.

Ai nhận, nhận ở đâu:

- **Giao trong chat trên dashboard**: kết quả hiện thành một tin của Naota **ngay trong cuộc trò chuyện đó**. Server ghi vào lịch sử phiên trước rồi mới đẩy lên, nên đóng tab hay F5 rồi mở lại vẫn thấy. Nếu bạn đang xem cuộc trò chuyện khác, tin vẫn nằm ở phiên gốc, và phiên đó nổi lên trong **Lịch sử**.
- **Giao trong chat Telegram**: báo về đúng người đã nhắn, vì việc mang theo chat id của họ.
- **Không rõ ai giao** (tạo tay, không qua chat): báo vào khung chat **Naota Core** của brain đó, vào chuông, và Telegram của bạn nếu đã nối. Xem [Kênh Telegram](11-telegram.md).

> Trước đây chỉ có đường Telegram. Ai giao việc trên web mà chưa nối Telegram thì giao xong là im lặng hẳn: không trạng thái, không hồi âm. Giờ chat web là một kênh nhận báo thật, không cần Telegram nữa.

### Việc nào làm chuông kêu

Chuông **Tin báo** ở thanh trên chỉ hiện chấm đỏ (và chỉ đẩy thông báo ra ngoài trình duyệt) với việc **cần bạn ra tay**:

| Việc kết thúc ở | Có tin trong khung chat | Có trong hòm thư | Chấm đỏ và thông báo đẩy |
|---|---|---|---|
| Bị chặn | có | có | **có** |
| Chờ bạn duyệt kết quả | có | có | **có** |
| Chạy xong suôn sẻ | có | có | không |

Việc chạy xong vẫn nằm trong danh sách của chuông để bạn mở xem lại. Nó chỉ không gọi bạn, vì kết quả đã vào đúng khung chat nơi bạn giao việc rồi. Cách này được chọn vì trước đó chuông kêu liên tục ngay giữa lúc đang trò chuyện.

Cái giá phải trả: lúc bạn vắng mặt, việc chạy xong sẽ **không** có gì nhắc. Muốn xem thì mở chuông, hoặc mở lại cuộc trò chuyện đã giao việc.

## Thấy việc nền ngay trong khung chat

Ngay trên ô nhập của khung chat có một **dải việc nền**. Dải chỉ hiện khi thật sự có gì đó đang sống, và chỉ trả lời một câu: lúc này có gì đang chạy cho bạn không.

- **Xanh**: có việc **đang chạy thật**. Chấm nhấp nháy.
- **Vàng**: việc **đã giao mà không tự chạy**, vì chế độ dispatcher chưa phải **AI tự vận hành**. Dải nói luôn phải bật ở đâu.
- **Xám**: chỉ còn loop hoặc nhắc hẹn đang chờ tới giờ.

Dải gom cả ba nguồn: việc Kanban, [loop và nhắc hẹn](08-viec-dinh-ky.md). Việc giao từ chính cuộc trò chuyện đang mở có viền riêng và được đếm riêng ("2 việc đang chạy ngầm · 1 của hội thoại này"), vì "máy đang bận" và "việc của tôi đang chạy" là hai chuyện khác nhau. Bấm **Mở Việc cần làm** ở góc phải để mở bảng đầy đủ.

Dải tự hỏi lại server vài giây một lần, và hỏi ngay khi một lượt chat xong hoặc một việc nền vừa báo kết quả. Không có việc nào thì dải ẩn hẳn, không chiếm chỗ của khung chat.

> Vì sao có dải này: trước đây khung chat không nói một chữ nào về việc nền. Nhìn vào thì "Naota đang chạy việc cho tôi" và "Naota quên mất rồi" giống hệt nhau. Muốn biết thì phải tự nghĩ ra việc mở trang này, mà chẳng ai có lý do để nghĩ ra.

## Naota tự đính chính khi lỡ hứa suông

Cuối mỗi lượt chat, server dò xem câu trả lời có hẹn báo lại không ("có kết quả em báo ngay", "xong em báo anh", "anh chờ em chút"), rồi so với việc nền đang có thật. Hứa mà không có gì đang chạy thì Naota tự thêm một dòng đính chính ngay dưới câu trả lời. Dòng đó nói rõ sẽ không có báo cáo nào tự về, và bạn cần làm gì tiếp.

Đây không phải kiểm duyệt. Nó không chặn, không sửa câu trả lời, chỉ nói thêm sự thật ở bên dưới. Lý do: một lượt trả lời kết thúc ngay khi Naota nói xong. Không có gì đánh thức Naota dậy để làm nốt. Một lời hẹn không đi kèm việc nền là lời hẹn sẽ không bao giờ thành.

## Giao việc bằng lời trong chat

Bạn không bắt buộc phải mở trang này. Cứ nói trong chat, ví dụ "giao việc nền: rà lại toàn bộ note trong Wiki tháng này rồi liệt kê note thiếu liên kết". Naota tự tạo một việc trong hàng đợi, gắn kèm danh tính người đang nói để báo kết quả về đúng chỗ.

Naota được dạy chọn công cụ nhỏ nhất mà đủ dùng. Nó chỉ tạo việc khi việc đó **làm một lần, và cần chạy nền hoặc cần duyệt**. Câu hỏi trả lời được ngay thì nó trả lời luôn. Việc lặp theo chu kỳ hay theo giờ cố định thì nó chuyển sang [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md).

Việc tạo qua chat vẫn nằm trong hàng đợi của brain đang chat, và vẫn phải có chế độ **AI tự vận hành** mới tự chạy. Bảng đang **Tắt** thì việc chỉ nằm chờ, tới khi bạn bật chế độ hoặc bấm **Chạy nhịp ngay**.

Naota **nói rõ điều đó ngay lúc giao**. Giao việc vào bảng đang **Tắt** hay **Quan sát** thì nó báo lại rằng việc mới xếp hàng chứ chưa chạy, kèm cách bật. Trước đây nó luôn kết bằng "Việc chạy nền, kết quả tự về" dù chế độ là gì. Đó là một lời hứa sai mà chính Naota không có cách nào biết là sai. Trong đúng trường hợp này, dải việc nền ở khung chat cũng chuyển sang màu vàng.

Việc giao từ chat chạy được trên **mọi bộ não**, nhờ tool `naota_task`. Trước đó chỉ Claude Code và ChatGPT/Codex giao được việc từ chat, vì đường duy nhất là gọi HTTP bằng lệnh máy, mà chỉ hai engine đó chạy lệnh được. Các engine API (OpenRouter, OpenAI, Anthropic, Gemini, Groq, Ollama) thì nhận lời rồi không làm gì, cũng không báo lỗi. Nếu bạn từng gặp cảnh "bảo giao việc mà bảng vẫn trống", rất có thể là lỗi đó.

Hai điều nên biết về tool này:

- **Việc giao trong chat mặc định ở mức `full`.** Mức full cho phép việc tự thao tác thật ra bên ngoài (tạo đơn, tiêu tiền, chạy quảng cáo, gửi tin), và những thao tác đó không quay lại được. Muốn nhẹ hơn thì nói lúc giao: "chỉ viết nháp" là mức `auto`, "chỉ đọc rồi gợi ý" là mức `suggest`.
- **Không chuyển cột, không duyệt việc đang chờ duyệt.** Những thao tác đó cần nhìn thấy bảng, nên chỉ làm ở trang này. Riêng huỷ việc thì nói trong chat được ("huỷ việc soạn báo cáo"). Naota huỷ y như nút Huỷ việc ở trang này: việc đang chạy thì dừng ngay, và lý do bạn nói được ghi vào nhật ký của việc.

## Việc do trang Tự học đề xuất

Trang **Ghi nhớ** có một công tắc năng lực tên **Bảng việc**, cho phép engine học tự đề xuất việc nền từ hội thoại. Ở bản hiện tại, công tắc này **mặc định tắt**. Lý do: khi soi một bảng thật, phần lớn việc máy tự đề ra là thứ worker không màn hình không làm nổi (cần cookie, cần gửi tin ra ngoài, chỉ ngồi chờ người khác duyệt, đụng tới repo ngoài brain). Giờ việc chỉ sinh ra khi bạn bảo thẳng.

Nếu bạn tự bật lại, các rào chắn sau vẫn còn:

- Mỗi lượt học tạo tối đa 3 việc, và chỉ lấy đề xuất đủ tự tin.
- Đề xuất chứa secret hoặc chứa câu tiêm lệnh thì bị chặn luôn.
- Một cửa gác "việc không làm nổi" loại trước những việc cần đăng nhập, OTP, QR, việc gửi hay đăng ra ngoài, việc chỉ là chờ người khác trả lời, và việc đụng tới mã nguồn ngoài brain. Lý do bị loại được ghi vào nhật ký học.
- Việc do Tự học tạo đi thẳng vào bước đặc tả như việc bạn tự giao, và **không** bị buộc chờ duyệt. Chỉ khi thiếu thông tin, thiếu quyền, hoặc bạn bật cờ duyệt, thì mới cần bạn.

Xem thêm ở [Tự học](22-tu-hoc.md).

## Dữ liệu của bảng nằm ở đâu

- **Dữ liệu chính**: file `kanban.sqlite3` trong thư mục state của Naota (biến `NAOTA_STATE_DIR`, mặc định là thư mục `server/`). File này giữ vòng đời, các lần chạy và nhật ký sự kiện. Nó cố ý nằm ngoài brain, để đồng bộ git không ghi đè lên việc đang chạy.
- **Sổ thao tác ra ngoài**: file `once_ledger.sqlite3`, nằm cạnh `kanban.sqlite3`. Nó ghi thao tác nào của việc nào đã làm xong. Dòng đã xong quá 30 ngày thì tự xoá.
- **Bản sao để đọc**: `Naota/kanban.json` trong brain, được ghi lại mỗi khi bảng đổi. File này để sao lưu và để bản Naota cũ đọc được. Sửa tay vào file này không thay đổi gì trong hàng đợi thật.
- Bảng cũ từ các bản Naota trước được nhập vào đúng một lần. Việc còn kẹt ở "đang chạy" của tiến trình cũ được đưa về hàng đợi.
- Việc đã hoàn thành hoặc đã huỷ quá **3 ngày** thì tự vào lưu trữ, để bảng không phình to.

## Các con số kỹ thuật

- Số worker chạy cùng lúc: 2. Đổi bằng biến môi trường `NAOTA_KANBAN_MAX_WORKERS`, giới hạn từ 1 tới 8, tính chung cho mọi brain.
- Dispatcher quét 5 giây một lần, và được đánh thức ngay khi có việc mới.
- Giữ việc tối đa 90 giây mỗi lần, báo sống 20 giây một lần.
- Bước đặc tả chạy tối đa 3 phút.
- Một lần chạy của worker không giới hạn thời gian. Muốn đặt giới hạn thì dùng biến môi trường `NAOTA_BG_MAX_WALL_S` (số giây).
- Thử lại tối đa 3 lần.
- Kết quả lưu tối đa 20.000 ký tự.
- Màn hình làm mới 3 giây một lần.

## Gọi thẳng bằng API

Trang web không có nút cho mọi việc server làm được. Các endpoint dưới đây có thật, dùng khi bạn muốn tự động hoá, hoặc muốn dọn bảng hàng loạt. Mọi tham số gửi dạng form, kèm `brain=<tên brain>`:

| Endpoint | Làm gì |
| --- | --- |
| `GET /kanban` | Trả toàn bộ dữ liệu bảng |
| `GET /kanban/health` | Chế độ, tình trạng dispatcher, số việc theo từng trạng thái |
| `GET /kanban/task/show?id=...` | Một việc, kèm các lần chạy và nhật ký sự kiện |
| `POST /kanban/task` | Tạo việc. Ngoài các ô trên form còn nhận `chat_id`, `capability`, `execution_mode`, `deps` (các id cách nhau bằng dấu phẩy) và `idempotency_key`. Cần đăng nhập. Trong khung chat thì dùng tool `naota_task` |
| `POST /kanban/run` | Chạy đúng một việc theo id |
| `POST /kanban/task/move` | Chuyển việc sang trạng thái khác |
| `POST /kanban/task/answer` | Trả lời việc đang dừng để hỏi: gửi `id` và `answer`. Việc về hàng đợi và chạy tiếp với câu trả lời |
| `POST /kanban/purge` | Xoá hẳn việc đã kết thúc. Mặc định chỉ xoá việc đã lưu trữ và đã huỷ. Thêm `include_done=1` thì xoá cả việc đã hoàn thành |
| `POST /kanban/clear` | Xoá sạch bảng, trừ việc đang chạy. Không lấy lại được |

Hai endpoint dọn dẹp cuối bảng cố ý không có nút trên giao diện, vì chúng xoá thật.

## Mẹo dùng

- Viết goal theo kiểu "cần ra cái gì", đừng viết "hãy suy nghĩ về". Ô **Ngữ cảnh và đầu ra mong muốn** nói càng rõ file đích, độ dài, nguồn số liệu thì điều kiện hoàn thành càng sát, và worker càng ít lạc hướng.
- Việc quan trọng thì tick **Làm xong thì duyệt kết quả**. Bạn tốn thêm một lần bấm, nhưng chắc chắn được đọc kết quả trước khi coi là xong.
- Muốn thử một việc ngay mà chưa muốn bật tự chạy: để chế độ **Quan sát**, giao việc, rồi bấm **Chạy nhịp ngay**.
- Việc cần số liệu thật (doanh thu, lịch, quảng cáo) thì ghi rõ nguồn trong goal, ví dụ "lấy từ POS". Khi đó bước đặc tả chọn `mcp-read`, và worker mới được mở các kết nối. Xem [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md).
- Bảng đầy việc hỏng do thử nghiệm thì đừng xoá từng thẻ. Bấm **Xóa khỏi bảng** cho vài thẻ cần giữ lịch sử, còn lại cứ để chúng tự vào lưu trữ sau 3 ngày.
- Trước khi kết luận "AI làm sai", hãy đọc **Nhật ký lifecycle** trong ngăn chi tiết. Rất hay là câu trả lời nằm ở đó: việc bị thu về vì quá hạn giữ, hay bị hạ quyền vì thuộc nhóm thao tác ra ngoài.

## Gặp trục trặc

**Đầu trang ghi "Dispatcher đang chạy" mà không việc nào nhúc nhích.**
Đó là hai chuyện khác nhau. Dòng đó chỉ nói tiến trình điều phối của server đang sống. Việc có được nhận hay không là do **Chế độ dispatcher** của brain này. Hãy đặt về **AI tự vận hành**.

**Bấm "Chạy nhịp ngay" mà không thấy gì.**
Không có việc nào đang sẵn sàng: hàng đợi trống, việc đang chờ việc khác, hoặc đã đủ 2 worker đang chạy. Xem ô **Đang chờ** và **Worker đang chạy** để biết bạn đang ở trường hợp nào.

**Việc cứ nằm ở "AI đang đặc tả".**
Bước đặc tả cần một lượt chạy model nền. Engine nền chưa sẵn sàng hoặc hết hạn mức thì việc về hàng đợi và thử lại. Kiểm trang [Models & engine](10-models-va-engine.md) và trang [Mức dùng](23-muc-dung-token.md). Khi không gọi được model nền, Naota vẫn có đường dự phòng: đoán capability theo từ khoá, để hàng đợi không đứng hẳn.

**Việc bị chặn với lý do "Task cần hành động ra ngoài. Chỉ worker mode=full mới được thực thi."**
Đây là rào an toàn, không phải lỗi. Việc của bạn thuộc nhóm gửi tin, đăng bài, tạo đơn hay sửa thứ gì ở bên ngoài. Nếu bạn thật sự muốn nó tự làm, hãy giao lại và viết rõ trong goal rằng bạn cho phép tự hành động. Nếu không, để Naota soạn nháp còn bạn tự bấm gửi.

**Việc bị chặn với lý do bắt đầu bằng "Worker cần thêm thông tin".**
Worker thấy thiếu một quyết định mà đoán bừa thì có hại. Bạn chỉ cần trả lời câu hỏi trên thẻ (hoặc trong chat), việc tự chạy tiếp.

**Không bấm được "Xóa khỏi bảng" hay "↻ Thử lại".**
Việc đang chạy thì không đổi trạng thái được. Bấm **Dừng task** trước, chờ thẻ rời khung **Đang hoạt động**, rồi làm lại.

**Việc xong rồi mà không thấy báo ở đâu.**
Muốn kết quả về đúng khung chat web thì việc phải mang mã phiên chat. Naota tự gắn mã khi bạn giao bằng lời trong chat. Việc tạo tay ở trang này hoặc bằng lệnh curl không có mã phiên, nên kết quả vào khung chat Naota Core của brain và vào chuông. Nếu Telegram vẫn im: bot chưa bật, hoặc chat id chưa có trong danh sách cho phép. Xem [Kênh Telegram](11-telegram.md).

**Naota hứa "em sẽ đợi các việc chạy xong rồi tổng hợp" mà không bao giờ tổng hợp.**
Đó là lời hứa suông, và đã bị cấm. Lượt trả lời của Naota kết thúc ngay khi nó nói xong, không có gì đánh thức nó dậy để tổng hợp. Việc nền chỉ tự đẩy kết quả **thô** về khung chat. Muốn có bản tổng hợp thì giao thêm một việc chuyên tổng hợp (dùng `deps` trỏ tới các việc trước), hoặc nhắn lại một câu sau khi kết quả đã về.

**Bảng trống trơn dù hôm qua còn việc.**
Có ba khả năng, xếp theo mức hay gặp: bạn đang ở **brain khác** (đổi brain ở đầu dashboard), việc đã kết thúc quá 3 ngày nên tự vào lưu trữ, hoặc ai đó đã gọi endpoint dọn bảng.

**Việc nền ăn hết hạn mức của bạn.**
Mỗi việc là một phiên AI thật. Giảm số worker chạy cùng lúc bằng `NAOTA_KANBAN_MAX_WORKERS=1`, hoặc đặt chế độ về **Tắt** khi không cần. Theo dõi mức tiêu ở trang [Lượng dùng](23-muc-dung-token.md), nơi tách riêng "Naota (tự chạy)" và "Do bạn tự gõ".

## Đọc thêm

- [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md): việc lặp theo chu kỳ và nhắc hẹn theo giờ.
- [Tự học](22-tu-hoc.md): engine học và công tắc đề xuất việc.
- [Agents & Workflows](07-agents-va-workflows.md): workflow dùng cho ô Route.
- [Models & engine](10-models-va-engine.md): engine nào đang chạy worker.
- [Kênh Telegram](11-telegram.md): nơi nhận báo cáo việc.
- [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md): nguồn số liệu thật cho việc `mcp-read`.
- [Mức dùng: token & chi phí](23-muc-dung-token.md): việc nền tiêu bao nhiêu.
- [Task & Dataview trong note](19-task-va-dataview.md): ô việc trong file markdown, khác hẳn trang này.
- [Cấu hình .env](16-cau-hinh-env.md): `NAOTA_STATE_DIR`, `NAOTA_KANBAN_MAX_WORKERS`.
