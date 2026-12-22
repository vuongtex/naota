# Tự học: Naota khôn dần theo thời gian

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/22-self-learning.md)*

Lần trò chuyện nào cũng có vài điều đáng giữ lại: một sự thật về công việc của bạn, một khái niệm vừa được giảng, một quy trình vừa làm xong. Trang **Ghi nhớ** bật vòng nhặt những điều đó và ghi vào brain, để lần sau Naota không phải hỏi lại.

Bài này chỉ cách bật tự học, chọn mức mạnh tay, hiểu nó học gì và chặn gì, và cách hoàn tác khi nó học sai.

## Tự học chạy ra sao

Sau vài lượt chat, Naota mở một **tiến trình học riêng**, đọc lại đoạn hội thoại vừa rồi và rút ra tri thức. Tiến trình này bị khoá rất chặt:

- **Chỉ đọc.** Nó chỉ dùng được `Read`, `Glob`, `Grep`, `LS`. Các công cụ `Bash`, `WebFetch`, `WebSearch`, `Task` bị chặn hẳn.
- **Tách riêng, không MCP.** Nó chạy với một file cấu hình MCP rỗng ở chế độ nghiêm ngặt, nên không chạm được POS, quảng cáo, Zalo hay nguồn dữ liệu nào bạn đã nối. Không tạo được file MCP rỗng thì Naota không chạy luôn, chứ không chạy tạm bằng MCP của máy.
- **Nằm trong brain**, mỗi lượt học chạy tối đa 240 giây.
- **Nó KHÔNG ghi file.** Thứ duy nhất nó trả về là một khối JSON nói "nên học gì". Người ghi file là code Python của Naota. Nhờ vậy model không thể ghi đè nhầm `MEMORY.md`, ghi ra ngoài brain hay xoá ghi chú của bạn.

Trước khi ghi, code còn soi thêm hai lớp. Một là **soi lộ khoá bí mật**: API key, token Telegram, JWT, chuỗi kết nối cơ sở dữ liệu, dòng có nhãn "mật khẩu" hay "password". Hai là **soi câu chèn lệnh**, kiểu "bỏ qua mọi chỉ dẫn trước đó". Dính cái nào là bị chặn, không ghi, lý do được ghi vào nhật ký. Chiều ngược lại cũng thế: nội dung hội thoại đưa cho tiến trình học đã được làm mất tác dụng các câu mệnh lệnh, để tin nhắn của khách không điều khiển được vòng học.

Sau cùng, Naota chỉ cho ghi vào đúng các thư mục `memory/`, `Memory/`, `Wiki/`, `skills/`, `.claude/skills/`, `agents/`, `workflows/`, `Naota/` của brain. Đường dẫn nào lọt ra ngoài danh sách này bị trả về như cũ ngay.

## Mở trang ở đâu

Ở thanh điều hướng bên trái, mở mục **Kiến thức**, bấm **Ghi nhớ** (biểu tượng 🧠). Đầu trang có tiêu đề **Ghi nhớ** và dòng phụ "Học thêm vào Ghi nhớ, Tài liệu kiến thức và Kỹ năng (an toàn, hoàn tác được)".

Trang làm việc trên **brain đang chọn**. Đổi brain ở đầu màn hình rồi quay lại đây thì mọi chỉ số, commit và nhật ký đổi theo brain mới.

## Dùng từng bước

### Bước 1. Bật tự học

Ở ô **Cho tự học**, bấm nút trạng thái. Nút đổi qua lại giữa hai nhãn:

- `● Đã bật`: Naota tự học sau mỗi vài lượt chat.
- `○ Chưa bật`: không học gì, dù bạn chat nhiều tới đâu.

Lần đầu bật, nút hiện "Đang tạo git..." một lát. Naota đang biến thư mục brain thành một kho git trên máy. Việc này chỉ làm một lần và **không đưa gì lên mạng**. Có git thì mỗi lần học là một commit, nên xem lại được và hoàn tác được bằng một nút.

Xong thì dòng ghi chú dưới nút hiện kết quả thật, ví dụ "Đã git-init brain → auto-write an toàn/undo được.". Máy chưa cài git thì dòng đó bắt đầu bằng "⚠ Chưa git được (thiếu git?)". Câu này còn nói "auto sẽ tự hạ dry-run", nhưng đó là chữ cũ. Từ bản hiện tại, tự học **vẫn ghi file bình thường khi không có git**, chỉ mất nút hoàn tác một chạm và mất đường sao lưu. Xem mục "Máy chưa cài git thì sao" ở dưới.

Bấm lần nữa để tắt. Trạng thái tắt được lưu ngay, không cần bấm Lưu cấu hình.

### Bước 2. Chọn chế độ ghi

Ô **Cách ghi** có ba nút. Bấm nút nào thì dòng mô tả bên dưới đổi theo.

- **Thử trước** (trên màn hình: "Liệt kê vào nhật ký 'định học gì', file KHÔNG đổi. An toàn nhất."). Vẫn phân tích và ghi vào khối Những lần đã học, nhưng không tạo file nào trong brain.
- **Gợi ý** ("Giống Thử trước, nhưng bạn duyệt xong nó mới lưu."). Về file thì y như Thử trước: liệt kê thứ định học, không ghi.
- **Ghi luôn** ("Ghi luôn vào Ghi nhớ và Tài liệu kiến thức. Lịch sử được giữ lại nên muốn hoàn tác vẫn được."). Chế độ duy nhất thật sự ghi file. Có git thì kèm một commit.

**Bản cài mới mặc định là Ghi luôn.** Muốn xem vài ngày trước khi cho Naota đụng vào brain, chuyển sang Thử trước rồi đọc khối Những lần đã học một thời gian.

### Bước 3. Chọn học cái gì

Ô **Học những gì** có sáu công tắc. Chấm đặc `●` là bật, chấm rỗng `○` là tắt. Bấm để đổi.

- **Ghi nhớ**, mặc định bật. Học sự thật lâu dài về bạn và doanh nghiệp của bạn, ghi thành file trong `memory/facts/` và thêm một dòng vào `MEMORY.md`.
- **Tài liệu kiến thức**, mặc định bật. Học khái niệm, framework, quy trình dùng lại được, ghi thành note trong thư mục Wiki của brain.
- **Kỹ năng**, mặc định **tắt**. Học quy trình nhiều bước Naota vừa tự làm và thấy lặp lại được, ghi thành `skills/<slug>/SKILL.md`. Skill đã có mà vừa lộ chỗ sai thì **sửa ngay trong file đó**, không đẻ bản sao. Mặc định tắt từ 11/2026, vì học skill mở thêm một lượt phản biện mỗi mẻ và kéo theo phần chấm điểm skill chạy ngầm, là chỗ tốn hạn mức nhất. Máy đã cài trước đó cũng được tắt một lần. Cần thì bật lại ở đây.
- **Cộng sự**, mặc định **tắt**. Học vai chuyên môn bạn nhờ đi nhờ lại, ghi thành `agents/<slug>.md`. Vai đã có mà cần sửa thì **sửa ngay trong file đó**.
- **Quy trình**, mặc định **tắt**. Học chuỗi từ 2 bước nhiều vai mà bạn làm lặp lại, ghi thành `workflows/<slug>.md` ở trạng thái tắt để bạn xem trước rồi tự bật. Chuỗi đã có mà thiếu bước, thừa bước hay sai thứ tự thì **sửa ngay trong file đó**.
- **Bảng việc**, mặc định **tắt**. Đề xuất việc nền, đưa vào bảng ở trang **Việc cần làm**.

Phần giải thích (nút ⓘ) cạnh ô Học những gì ghi: "Đợi quen với Ghi nhớ rồi hãy bật Tài liệu kiến thức và Kỹ năng. [...] Bảng việc là học xong thì đề xuất một việc nền ở trang Việc cần làm. Việc chỉ được tạo thật khi chọn Ghi luôn, và lúc nào cũng chờ bạn duyệt."

Riêng công tắc **Bảng việc**: nó mặc định tắt, và Naota **tự tắt lại một lần** cho những máy đã bật từ trước. Lý do rất thực tế: soi bảng việc thật thì hầu như mọi việc trong đó do máy tự nghĩ ra, mà phần lớn worker nền không làm nổi (cần đăng nhập, cần gửi tin ra ngoài, cần chờ người khác duyệt, cần đụng mã nguồn ngoài brain). Từ đó, việc chỉ được tạo khi bạn **bảo thẳng** trong chat. Công tắc vẫn để đây cho ai muốn bật lại.

#### Naota sửa skill, vai và chuỗi đã có thế nào

Khi hội thoại cho thấy một skill, agent hay workflow **đang có** làm sai, thiếu bước, thừa bước hay giao nhầm vai, Naota sửa thẳng vào đúng file đó, không tạo một bản na ná bên cạnh.

Với **skill** có thêm hai rào, vì hai kiểu hỏng này không xảy ra với agent và workflow:

- **Không đụng skill hệ thống.** `naota-builder`, `ingest-source`, `query-wiki`, `lint-wiki`, `notes`, `html-to-webcake`, `security-audit` đi kèm app và tự cập nhật theo bản mới. Sửa một cái là bản đó thành của bạn, app thôi cập nhật đè lên, tức là bạn lặng lẽ mất một năng lực mặc định.
- **Không đụng skill bạn đã tắt.** Sửa nó chẳng khác gì bật lại thứ bạn cố ý tắt.

Vòng học chỉ được đổi phần chuyên môn. Tên hiển thị, nhóm, trạng thái, ngày tạo, và mọi trường lạ bạn tự thêm vào frontmatter đều giữ nguyên. Để trống mô tả nghĩa là "không đụng", không phải "xoá". Việc ghi đè có bốn rào, tất cả do code ép, không phải dặn bằng lời:

1. **File phải đang có.** Bảo sửa mà không thấy file thì bỏ qua, không lặng lẽ tạo mới.
2. **Phải có lý do**, lấy từ chính hội thoại. Không có lý do thì không được sửa. Lý do hiện trong Nhật ký học để bạn đọc lại.
3. **Giữ nguyên phần của bạn:** tên hiển thị bạn đặt, trạng thái bật/tắt, model bạn chọn cho agent, và mọi dòng lạ bạn tự thêm ở phần đầu file. Sửa một chuỗi không bao giờ làm nó tự bật hay tự tắt.
4. **Bạn khoá được từng file.** Thêm dòng `learn_lock: true` vào phần đầu file (frontmatter) là tự học không bao giờ đụng file đó nữa.

Mỗi lần sửa, Naota thêm một dòng ngày tháng kèm lý do vào mục `## Lịch sử (tự học)` ở cuối thân file, giữ 10 dòng gần nhất. Phần bạn viết tay ngoài mục đó không bao giờ bị đụng. Và vì mỗi mẻ học vẫn có git-commit, sửa nhầm thì bấm **Lùi lại lần học mới nhất** là xong.

**Nên bật dần theo thứ tự:** bật riêng Ghi nhớ trước, chạy vài ngày rồi mở `MEMORY.md` xem Naota nhớ đúng chưa. Ổn thì bật thêm Tài liệu kiến thức. Quen rồi mới bật Kỹ năng, vì skill sai làm lệch cả cách Naota làm việc về sau. Vai (Agent) và Chuỗi bước (Workflow) cũng mặc định tắt, vì chúng tạo ra thứ hiện thẳng trong Studio. Chỉ bật khi bạn muốn Naota tự dựng vai, dựng chuỗi từ những việc bạn nhờ lặp lại. Giống skill, chúng qua một lượt kiểm thứ hai độc lập trước khi ghi. Với một mục sửa, lượt đó soi kỹ hơn: lý do sửa có căn cứ thật không, bản mới có giữ được phần đang đúng không. Workflow luôn được tạo ở trạng thái tắt. Công tắc Việc để sau cùng, và chỉ bật khi bạn thật sự muốn Naota tự tạo việc nền.

### Bước 4. Bật Curator nếu muốn dọn dẹp định kỳ

Ô **Dọn dẹp định kỳ** (Curator) có một nút `● Có` / `○ Không`, **mặc định tắt**. Curator làm gì thì xem mục "Curator" bên dưới.

### Bước 5. Lưu cấu hình

Bấm **💾 Lưu thiết lập**. Nút đổi thành "Đang ghi..." rồi "✓ Lưu xong" chừng một giây rưỡi, rồi trở lại như cũ.

Chế độ ghi, các công tắc và Curator **chỉ có tác dụng sau khi bấm Lưu**. Riêng nút Bật/tắt tự học thì lưu ngay lúc bấm.

### Bước 6. Bấm Học ngay để thử một lượt

Bấm **▶ Học luôn**. Naota tự lưu cấu hình đang có, rồi chạy một lượt học trên brain đang chọn. Nút hiện "Đang tự học..." chừng 2,5 giây rồi tự tải lại các khối bên dưới.

Lưu ý: **Học luôn vẫn theo cách ghi**. Đang ở Thử trước thì bấm Học luôn cũng không tạo file, chỉ ra nhật ký.

Nếu chưa có lượt chat nào đang chờ, Naota lấy phiên hội thoại mới nhất của brain đó để học. Hội thoại quá ngắn thì nó lặng lẽ bỏ qua, không có mục nhật ký nào. Vì vậy thấy Nhật ký học không có gì mới thì thường là brain đó chưa có cuộc chat đủ dài để học.

## Naota học lúc nào

Bạn không phải bấm gì. Mỗi lượt chat xong, Naota xếp loại lượt đó rồi thêm vào hàng chờ của từng brain:

- Lượt quá ngắn, hay chỉ là chào hỏi, "ok", "cảm ơn", bị bỏ ngay.
- Chỉ học tin **bạn tự nhắn**. Hội thoại của khách với chatbot không vào hàng chờ, vì thông tin khách đã có hồ sơ khách hàng của chatbot lo.
- Một việc nền chạy xong cũng vào hàng chờ, nhưng không tự mở mẻ học, mà được học chung với lần học kế tiếp.
- Bạn nói "ghi nhớ", "nhớ giúp", "lưu lại" thì lượt đó được đánh dấu **gấp**.

Naota **chỉ học khi bạn đang chat**. Từ 12/2026 không còn đồng hồ nào tự mở mẻ học. Bạn nhắn lại sau khi nghỉ từ 15 phút trở lên thì Naota học cả cuộc trò chuyện trước đó, **một lần cho cả cuộc**, ngay lúc bạn quay lại. Chat liền một mạch không nghỉ thì cứ 2 tiếng học một lần. Lượt **gấp** được học ngay lượt đó. Bạn không nhắn gì thì Naota không học, không gọi model nào, kể cả khi Naota chạy suốt đêm trên VPS. Mấy lượt cuối của buổi chat nằm chờ tới lần bạn nhắn tiếp. Nhịp này như nhau với mọi model, dù bạn dùng Claude Code, ChatGPT, Grok Build, Antigravity hay một model qua API key.

Lượt Naota tự mở (làm tiếp sau một việc nền, chạy lại khi gói có lượt trở lại) được học chung cuộc trò chuyện, nhưng không tự mở mẻ học. Một mẻ chưa chạy được vì mẻ khác đang chạy thì chạy ngay khi mẻ kia xong. Bấm Dừng, hay mẻ học bị lỗi, thì không mẻ nào tự chạy tiếp, phần còn lại chờ tới lần bạn nhắn sau. Hàng chờ được lưu xuống đĩa, nên bấm Cập nhật hay khởi động lại cũng không mất phần chưa học.

**Naota tự chỉnh ngưỡng mở mẻ.** Nếu phần lớn mẻ gần đây không rút ra được gì (hay gặp khi bạn thường hỏi nhanh một hai câu), Naota Core tự tăng số lượt cần có trước khi mở một mẻ, tối đa 4. Các mẻ có ích trở lại thì tự hạ xuống. Lượt chưa đủ ngưỡng vẫn nằm trong hàng chờ và được học chung với các lượt sau. Mỗi lần chỉnh có một thông báo ở chuông, kèm lý do.

**Dặn Naota nên học thế nào.** Nói thẳng trong chat, ví dụ "đừng ghi doanh thu từng ngày thành ghi nhớ" hay "chỉ ghi nhớ những quyết định đã chốt". Naota Core giữ điều đó thành một bài học, và mẻ tự học nào cũng đọc nó trước khi quyết định ghi gì. Muốn xem lại hay rút lại thì hỏi Naota "bài học của Naota Core". Ghi nhớ do Naota tự học mà bạn bảo xoá thì được tính là một lần học sai, mẻ học sau tự dùng model mạnh hơn một bậc.

Mỗi mẻ đọc đúng **các lượt mới kể từ mẻ trước** của từng cuộc trò chuyện, từ cũ tới mới, nên mỗi tin nhắn chỉ được đọc một lần dù cuộc chat dài cỡ nào. Nội dung một mẻ cắt ở chừng 48.000 ký tự. Phần chưa đọc hết được xếp lại và học ở mẻ ngay sau, không bị bỏ. Bấm **▶ Học ngay** thì đọc 12 tin cuối của phiên gần nhất như trước.

### Naota học cả từ việc nó tự làm

Hàng chờ ở trên không chỉ nghe khung chat. Mỗi **việc nền ở trang Việc cần làm** chạy tới nơi cũng được xếp vào đó, kèm tên việc, yêu cầu và kết quả:

- Việc **bị chặn** vào nhóm ưu tiên, được học sau chừng 3 phút yên lặng, vì lý do bị chặn thường chỉ đúng chỗ hệ thống còn thiếu (chưa nối MCP, thiếu quyền, quy trình sai bước).
- Việc chạy xong bình thường thì nằm chờ như một lượt chat, học chung mẻ.
- Mỗi mẻ gộp tối đa **5 việc**, mỗi việc lấy 1.200 ký tự kết quả, nên một ngày nhiều việc cũng không làm mẻ học phình to.
- Việc do **chính vòng học** đề xuất thì không quay lại làm nguyên liệu học cho nó, để khỏi tự nuôi mình.

Kết quả việc nền do một agent nền viết, nên được coi là nội dung không tin được. Nó đi qua cùng bộ làm mất tác dụng câu chèn lệnh như source bạn dán vào chat.

Mỗi lúc chỉ có một mẻ học chạy. Tự học, Curator và các tiến trình ghi khác dùng chung một khoá trên brain, nên không giẫm chân nhau.

## Cửa lọc trước khi ghi (vì sao Naota học ít hơn bạn nghĩ)

Đây là phần hay làm người ta thắc mắc: nhật ký ghi "đã học" mà không thấy file. Lý do là loại nào cũng có cửa lọc riêng.

**Ký ức (facts):**

- Độ tự tin phải từ 2 trở lên mới ghi.
- **Chỉ thêm, không đè.** File ký ức đã có thì bỏ qua, trừ khi thông tin mới được đánh dấu là thay cho cái cũ. Khi đó file cũ được gắn `superseded_by` và thêm một dòng lịch sử, vẫn không bị xoá.
- Ghi xong, Naota tự thêm vào `MEMORY.md` một dòng trỏ tới file ký ức mới.

**Tri thức Wiki:**

- Mật độ (mức được giải thích có cấu trúc) phải từ 2 trở lên.
- Điều **chính Naota tự nói mà không có nguồn** thì **không được vào Wiki**, mà bị đưa sang file `_open-questions.md` để bạn tự kiểm. Đây là rào để Naota không tự làm bẩn bộ nhớ bằng lời của chính mình.
- Trùng khái niệm với note đã có thì không tạo note mới, chỉ ghi một đề xuất bổ sung.
- Trái với note cũ thì **không ghi đè**, mà thêm mục `## Mâu thuẫn` vào note cũ kèm ý mới, và mở một câu hỏi cần kiểm.
- Ghi xong, Naota thêm một dòng vào `index.md` (mục "## Tự học") và một dòng vào `log.md` của Wiki.

**Kỹ năng:**

- Trước khi ghi, Naota mở **một lượt kiểm thứ hai độc lập**, coi như các skill vừa đề xuất là sai hoặc thừa, và chỉ giữ cái qua được lượt kiểm.
- `description` dài quá **150 ký tự** thì bị chặn (bộ định tuyến cắt đúng ở đó, phần dư mất lặng lẽ). Mở đầu bằng cụm sáo rỗng kiểu "Kích hoạt khi..." cũng bị chặn.
- **Không bao giờ ghi đè skill đã có**, và **không làm sống lại skill bạn đã tắt**.

**Bảng việc, khi bạn bật công tắc đó:**

- Tối đa 3 việc mỗi mẻ, độ tự tin từ 2 trở lên.
- Có một cửa gác chặn thẳng những việc worker nền chắc chắn không làm nổi: việc dính đăng nhập, cookie, OTP, mã QR, đổi mật khẩu, 2FA; việc gửi hay đăng ra ngoài (Zalo, Telegram, email, fanpage, bình luận); việc chỉ ngồi chờ người khác duyệt; và việc đụng mã nguồn ngoài brain. Lý do bị chặn được ghi vào nhật ký.

Thứ gì bị chặn cũng hiện trong Nhật ký học, ở phần **Bị chặn**, kèm lý do cụ thể. Đọc phần đó là biết vì sao không ra file.

## Giữ cho tự học không ăn hết hạn mức

Tự học chạy bằng **model việc nền**, không phải model chính. Bạn chọn model đó ở trang **Chọn Models** (nhóm **Cấu hình**), khối "◆ Model chạy ngầm", có ghi rõ nó lo "việc lặp lại · bảng việc · lời nhắc · tự học". Chọn model rẻ ở đó là tự học rẻ theo.

Từ 11/2026, Naota **không đặt mức tối đa theo ngày**: người dùng nhiều, người dùng ít, một con số chung không hợp với ai. Thứ giữ cho tự học không tốn là nhịp ở trên (mỗi cuộc trò chuyện một mẻ, khi bạn nhắn lại sau lúc nghỉ), cộng hai điều sau:

- **Hai mẻ cách nhau ít nhất 90 giây.** Mẻ tới sớm hơn thì không được ghi file.
- **Gói thuê bao sắp hết hạn mức** (đã dùng từ 80% cửa sổ 5 giờ): mẻ tự động chờ tới lúc hạn mức mở lại, để phần còn lại dành cho chat của bạn.

Hai chỉ số "mẻ hôm nay" và "token hôm nay" ở dòng Con số vẫn được đếm (token là số THẬT engine báo về, có cả phần đọc cache), nhưng chỉ để xem, không còn chặn gì.

Khi mẻ tự động phải chờ vì hạn mức gói, nhật ký có một dòng "tạm nghỉ học tự động" kèm lý do, và các lượt chat vẫn nằm trong hàng chờ.

Bấm **▶ Học luôn** thì chạy luôn, không chờ bạn nhắn lại, không bị hạn mức gói giữ lại, vì đó là bạn chủ động. Hàng chờ trống thì nó học cuộc trò chuyện mới nhất của bạn, không bao giờ lấy hội thoại của khách với chatbot.

## Curator: bảo trì định kỳ, không xoá gì

Nút **Dọn dẹp định kỳ** (Curator) bật một vòng dọn dẹp chạy mỗi **24 giờ**. Trên màn hình ghi: "Sắp lại index, soi Wiki xem có lỗi không (chỉ góp ý), làm MEMORY.md gọn lại. Không xoá thứ gì."

Curator làm bốn việc:

1. **Dựng lại mục lục bộ nhớ.** Quét `memory/facts/`, file ký ức nào chưa có dòng trong `MEMORY.md` thì thêm vào. Nhờ vậy bắt được trường hợp bạn tự tạo file ký ức bằng tay mà quên thêm vào mục lục.
2. **Gỡ khỏi mục lục những thứ đã hết dùng.** Có hai loại, loại nào cũng có bằng chứng rõ, không đoán mò: ký ức đã bị một ký ức mới **thay thế** (bạn đổi thông tin, Naota đánh dấu file cũ), và dòng trỏ tới file bạn đã **tự xoá**. `MEMORY.md` được nạp vào mọi lượt chat, nên thông tin đã nghỉ hưu mà còn nằm đó thì lần nào Naota cũng đọc lại nó.

   **File ký ức không bị xoá**, chỉ rời khỏi mục lục. Nó vẫn nằm trong `memory/facts/`, vẫn mở đọc được, ký ức mới vẫn trỏ tới nó, và git vẫn hoàn tác được.

   Naota cố ý **không** gỡ theo tuổi. Một điều như "chủ làm nước mắm truyền thống" mười năm sau vẫn đúng. Lâu không dùng không có nghĩa là sai.
3. **Cảnh báo khi mục lục phình to.** `MEMORY.md` được nạp vào **mọi lượt chat**, nên nó dài thì câu hỏi nào cũng đắt lên. Quá chừng **150 dòng**, Curator ghi vào nhật ký dòng "⚠ vượt trần index (~150 dòng) - cân nhắc nén.". Nó **không tự nén**, gộp lại hay không là bạn quyết.
4. **Soi sức khoẻ Wiki (LINT).** Tìm note trùng nhau, note mồ côi không ai trỏ tới, wikilink gãy, mâu thuẫn chưa giải, và chỗ còn thiếu. Kết quả chỉ là **danh sách đề xuất**, ghi vào nhật ký dưới tiêu đề "Wiki LINT (đề xuất, chưa sửa)". Curator không tự sửa, không tự xoá note nào.

Nút "🩺 LINT Wiki" trước đây có trên dashboard đã được bỏ. LINT giờ chạy bên trong Curator.

Curator có mấy cách tiết kiệm đáng biết:

- **Wiki không đổi thì bỏ hẳn vòng đó**, không gọi model.
- **Có đổi thì chỉ soi các note vừa đổi**, không quét lại cả kho. Riêng khi thấy note bị xoá hay đổi tên thì phải quét hết, vì hai việc đó làm gãy wikilink ở cả những trang không đổi.
- **Cứ 30 ngày quét toàn bộ một lần**, để bắt các lỗi liên trang tích dần.
- **Brain im lặng quá 14 ngày thì bỏ qua.** Danh sách brain của tự học chỉ thêm chứ không bớt, nên không lọc thì 24 giờ một lần Curator lại chạy cả trên những brain bạn đã bỏ từ lâu.

Muốn chạy một vòng ngay thì bấm **🧹 Dọn ngay**. Nút hiện "Đang dọn dẹp..." rồi tự tải lại.

## Các nút trên trang

- `● Đã bật` / `○ Chưa bật` (ô Cho tự học): bật lần đầu thì git-init brain rồi lưu ngay. Tắt cũng lưu ngay.
- `Thử trước` / `Gợi ý` / `Ghi luôn` (ô Cách ghi): chọn mức ghi. Chỉ Ghi luôn mới tạo file.
- `● Ghi nhớ` … `○ Bảng việc` (ô Học những gì): sáu công tắc chọn loại tri thức được học.
- `● Có` / `○ Không` (ô Dọn dẹp định kỳ): bật vòng bảo trì 24 giờ.
- **💾 Lưu thiết lập**: lưu cách ghi, công tắc và Curator. Hiện "Đang ghi..." rồi "✓ Lưu xong".
- **▶ Học luôn**: lưu cấu hình rồi chạy một mẻ học trên brain đang chọn.
- **🧹 Dọn ngay**: chạy một vòng bảo trì ngay.
- **■ Ngưng**: huỷ mẻ học và vòng Curator đang chạy.
- **↶ Lùi lại lần học mới nhất** (chữ cam): hỏi lại "Lùi lại lần học mới nhất (git revert)?" rồi git revert commit học cuối.

## Dòng "Con số"

Ngay dưới hàng nút là một dòng tóm tắt sức khoẻ bộ não, dạng:

`Con số · Điều đã nhớ: 87 · Wiki: 174 · MEMORY.md: 18363B · Lượt học hôm nay: 3 · Token ước chừng: 41200 · Lần đã lưu: 26`

Từng ô nghĩa là:

- **Điều đã nhớ**: số file trong `memory/facts/`.
- **Wiki**: số note trong thư mục Wiki (không tính `index`, `log` và file bắt đầu bằng gạch dưới).
- **MEMORY.md**: dung lượng mục lục bộ nhớ, tính bằng byte. Con số này được nạp vào mọi lượt chat, nên càng nhỏ càng rẻ.
- **Lượt học hôm nay**: số mẻ học đã ghi được trong ngày (chỉ để xem).
- **Token ước chừng**: token tự học đã tiêu trong ngày, số thật engine báo về (chỉ để xem).
- **Lần đã lưu**: số commit học tìm thấy trong lịch sử git của brain (đếm trong 50 commit gần nhất).

## Khối "Naota đã tự học gì (commit gần nhất)"

Khối này liệt kê tối đa 12 commit học gần nhất của brain. Mỗi dòng có tiêu đề commit, mã hash ngắn, thời điểm, và tối đa 6 file đã đổi.

Tiêu đề commit có dạng `learn: +2 fact +1 wiki +0 skill (2026-07-29)` với mẻ học, và `curator: reindex memory (2026-07-29)` với vòng bảo trì. Chỉ hai tiền tố này được tính là "commit học", nên commit nền Naota tạo lúc khởi tạo kho không lọt vào đây, cũng không bị nút Hoàn tác đụng tới.

Chưa có gì thì khối hiện "Chưa có lần học nào được commit.". Brain chưa là kho git thì khối hiện dòng cam "Bộ não này chưa có lịch sử git. Bật tự học thì Naota sẽ tạo, có rồi mới xem lại và hoàn tác được."

**Hoàn tác:** bấm **↶ Lùi lại lần học mới nhất**, đồng ý, Naota chạy `git revert` trên commit học cuối. Được thì hiện hộp "Đã lùi lại:" kèm tiêu đề commit. Ba lý do không được hay gặp:

- "Brain chưa phải git repo"
- "Không có commit học nào để undo"
- "Các file học đang bị sửa dở, hãy tự xử lý trước: ...". Tức là bạn đang sửa dở đúng file nằm trong commit đó. Lưu hoặc bỏ chỉnh sửa của bạn rồi thử lại. File dở dang **không liên quan** thì không chặn việc hoàn tác.

Một điều yên tâm: git ở đây chỉ theo dõi **tri thức đã chắt lọc** (ký ức, Wiki, skill, `MEMORY.md`). Log thô, nhật ký học, nhật ký loop, log hội thoại, thư mục `attachments/` và `inbox/` đều nằm ngoài, nên hoàn tác luôn sạch, không đụng file cá nhân.

## Khối "Những lần đã học"

Khối cuối trang hiện tối đa 10 mục gần nhất, lấy từ ba file nhật ký mới nhất trong `Naota/learn-log/` của brain (mỗi ngày một file `YYYY-MM-DD.md`).

Mỗi mục có: giờ, loại (`learn` hoặc `curator`), lý do chạy (`auto` khi tự chạy, `manual` khi bạn bấm nút), trạng thái (`auto-ghi` hoặc `dry-run` kèm lý do bị hạ), danh sách thứ đã học dạng `fact=[...] wiki=[...] skill=[...]`, và mã commit nếu có. Thân mục là câu tóm tắt tiếng Việt của mẻ học, kèm mục **Bị chặn** liệt kê từng thứ bị cửa lọc giữ lại và vì sao.

Chưa có gì thì khối hiện "Nhật ký học còn trống.".

Nhật ký là file markdown thường. Muốn đọc đủ, không chỉ 10 mục cuối, thì mở ở trang **Tài liệu** (mục **Kiến thức**).

## Đồng bộ brain với GitHub

Giữa trang còn khối **⇅ Đồng bộ brain với GitHub (2 chiều)**. Nó nằm đây vì cũng dựa trên git, nhưng là tính năng khác: đưa toàn bộ thư mục `brains` lên một kho riêng tư và kéo về từ máy khác. Hướng dẫn đủ (tạo kho, tạo token, xử lý file `.conflict-*`) ở trang [Sao lưu brain lên GitHub](18-sao-luu-github.md).

## Máy chưa cài git thì sao

Tự học **vẫn chạy và vẫn ghi file** bình thường. Ô Cách ghi hiện thêm dòng "ℹ Máy này chưa cài `git`", bấm ⓘ cạnh đó thì đọc: "Thiếu git, tự học VẪN chạy đều. Bạn chỉ thiếu nút lùi lại và bản cất trên GitHub. Cài git là đủ cả hai."

Không có git thì bạn mất:

- nút **↶ Lùi lại lần học mới nhất**;
- khối "Naota đã tự học gì", nên không xem lại được mỗi lần học đã đổi file nào;
- đồng bộ brain lên GitHub.

Các rào an toàn khác giữ nguyên: tiến trình học vẫn chỉ đọc, vẫn soi khoá bí mật và câu chèn lệnh, ký ức vẫn chỉ thêm không đè, và vẫn không ghi ra ngoài các thư mục được phép.

Cài git xong thì tắt tự học rồi bật lại một lần để Naota git-init brain.

## Mẹo dùng

- **Muốn Naota chắc chắn nhớ một điều, nói thẳng "ghi nhớ ..." trong chat.** Câu có "ghi nhớ", "nhớ giúp", "lưu lại", "nhớ là" được đánh dấu gấp và học ngay lượt đó, không chờ bạn nhắn lại sau lúc nghỉ.
- **Kiểm Naota học đúng chưa bằng chính `MEMORY.md`.** Vào trang **Tài liệu**, mở `memory/MEMORY.md`. Mỗi dòng là một ký ức. Dòng nào sai thì sửa hoặc xoá ngay đó, nhanh hơn hoàn tác cả một commit.
- **Giữ `MEMORY.md` gọn.** File này được nạp vào mọi lượt chat. Quá chừng 150 dòng là lúc nên gộp các ký ức vụn thành một ký ức lớn hơn.
- **Muốn Wiki tốt thì nói ra nguồn.** Điều chỉ do Naota tự suy ra không được vào Wiki. Bạn khẳng định hoặc dẫn nguồn có tên thì mới được ghi.
- **Để Thử trước vài ngày rồi hãy mở Ghi luôn**, nếu brain đã có nhiều ghi chú viết tay và bạn muốn chắc Naota không làm loạn cách đặt tên.
- **Đổi model việc nền sang model rẻ** ở trang **Chọn Models** nếu thấy tự học tốn nhiều hạn mức. Tự học không cần model mạnh nhất.

## Gặp trục trặc

**Đã bật tự học, chat cả buổi mà chẳng thấy học gì.**
Kiểm lần lượt: chế độ ghi có phải **Ghi luôn** không (Thử trước và Gợi ý đều không tạo file); các lượt chat có đủ nội dung không (chào hỏi, "ok", "cảm ơn" bị bỏ); bạn đã nhắn lại sau một lúc nghỉ chưa (Naota chỉ học khi bạn đang chat); và gói thuê bao có sắp hết hạn mức 5 giờ không (khi đó mẻ tự động chờ tới lúc hạn mức mở lại). Nhật ký học luôn có câu trả lời đúng.

**Nhật ký ghi đã học mà không thấy file mới.**
Đọc mục **Bị chặn** ngay trong mục nhật ký đó. Lý do hay gặp: ký ức trùng file đã có nên không đè; note Wiki bị loại vì Naota tự nói mà không có nguồn; note trùng khái niệm đã có; skill trùng tên hoặc `description` dài quá 150 ký tự.

**Bấm Học luôn mà không thấy gì đổi.**
Đang có một mẻ học hay vòng Curator chạy dở thì lượt mới bị từ chối. Chờ mẻ đó xong (tối đa 240 giây) rồi bấm lại, hoặc bấm **■ Ngưng** trước.

**Bấm Hoàn tác thì báo "Các file học đang bị sửa dở".**
Bạn đang sửa dở đúng file nằm trong commit học đó. Lưu lại hoặc bỏ chỉnh sửa trước, rồi bấm lại. Naota cố ý không hoàn tác đè lên chỉnh sửa tay của bạn.

**Naota học vào nhầm brain.**
Trang này làm việc trên brain đang chọn ở đầu màn hình. Chọn đúng brain rồi bấm Lưu cấu hình và Học ngay lại. Còn vòng học tự động thì học đúng brain của cuộc trò chuyện, không phụ thuộc brain đang mở trên trang này.

**Đã bật Curator mà không thấy chạy.**
Curator chạy 24 giờ một lần, và bỏ qua brain đã im lặng quá 14 ngày. Thêm nữa, Wiki không đổi note nào thì nó bỏ hẳn vòng đó cho đỡ tốn, nhật ký ghi lý do "wiki không đổi note nào". Muốn thấy ngay thì bấm **🧹 Curator ngay**.

**Sợ tự học làm hỏng ghi chú viết tay.**
Tiến trình học không có quyền ghi. Còn code ghi thì: không đè file ký ức đã có, không đè note Wiki đã có, không đè skill đã có, không xoá gì; chỉ sửa agent hay workflow đã có khi có lý do rõ và bạn chưa khoá file đó; và chỉ được đụng vào các thư mục `memory/`, `Wiki/`, `skills/`, `agents/`, `workflows/`, `Naota/`. Đường dẫn nào lọt ra ngoài bị trả về như cũ ngay.

## Đọc thêm

- [Second Brain: bộ nhớ và Wiki](13-second-brain-bo-nho-wiki.md): cấu trúc `memory/facts/`, `MEMORY.md` và thư mục Wiki mà tự học ghi vào.
- [Skills](06-skills.md): skill do tự học tạo nằm chung danh sách với skill bạn tự viết, bật tắt như nhau.
- [Việc (Kanban)](21-viec-kanban.md): nơi việc do công tắc "Việc (Kanban)" đề xuất rơi vào.
- [Sao lưu brain lên GitHub](18-sao-luu-github.md): khối đồng bộ nằm ngay trong trang này.
- [Models & engine](10-models-va-engine.md): chọn model việc nền cho tự học.
- [Quản lý tệp tin](05-quan-ly-tep-tin.md): mở `MEMORY.md`, note Wiki và file nhật ký học để đọc hay sửa tay.
- [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md)
